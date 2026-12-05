#!/usr/bin/env python3
"""display_lease.py: аренда X-дисплея стенда (T1).

- claim выдаёт разные номера 90–189 разным ключам, повторный claim того же
  ключа переиспользует аренду;
- явный занятый чужим живым X номер — отказ без сноса сокета;
- release гасит Xvfb владельца и освобождает номер;
- 12 одновременных аренд дают 12 номеров;
- visible читает 1c.display.visible из contour.local.json;
- db_status показывает аренду стенда (номер + pid).
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib
import display_lease

SCRIPT = REPO / "scripts" / "display_lease.py"
FAKE = """#!/bin/bash
n="${1#:}"
touch "$XUNIX_DIR/X$n"
echo $$ > "$X_LOCK_DIR/.X$n-lock"
exec -a "Xvfb :$n" sleep 120
"""


tmp = Path(tempfile.mkdtemp(prefix="display-lease-"))
fake_bin = tmp / "bin"
fake_bin.mkdir()
(fake_bin / "Xvfb").write_text(FAKE, encoding="utf-8")
(fake_bin / "Xvfb").chmod(0o755)
xunix = tmp / "x"
xunix.mkdir()
state = tmp / "state"
env = dict(os.environ)
env.update({
    "PATH": f"{fake_bin}:{env.get('PATH', '')}",
    "XUNIX_DIR": str(xunix),
    "X_LOCK_DIR": str(tmp),
    "DSH_1C_STATE_DIR": str(state),
})


def run(*args, **kwargs):
    return subprocess.run(["python3", str(SCRIPT), *args],
                          capture_output=True, text=True, env=env, **kwargs)


def parse(out: str) -> dict:
    return dict(line.split("\t", 1) for line in out.splitlines() if "\t" in line)


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


claims = []
try:
    # 1. два ключа — два разных номера
    a = run("claim", "--root", str(tmp / "p1"), "--key", "k1",
            "--log", str(tmp / "x.log"))
    b = run("claim", "--root", str(tmp / "p2"), "--key", "k2",
            "--log", str(tmp / "x.log"))
    da, db = parse(a.stdout), parse(b.stdout)
    _lib.check("T1: два ключа получают разные дисплеи",
               a.returncode == 0 and b.returncode == 0
               and da["display"] != db["display"]
               and 90 <= int(da["display"]) <= 189,
               f"a={a.stdout!r} {a.stderr!r}; b={b.stdout!r} {b.stderr!r}")
    claims.extend([int(da["pid"]), int(db["pid"])])

    # 2. повторный claim того же ключа — переиспользование
    again = run("claim", "--root", str(tmp / "p1"), "--key", "k1",
                "--log", str(tmp / "x.log"))
    re = parse(again.stdout)
    _lib.check("T1: свой стенд переиспользует аренду",
               again.returncode == 0 and re.get("reused") == "1"
               and re["display"] == da["display"] and re["pid"] == da["pid"],
               f"rc={again.returncode}, out={again.stdout!r}, err={again.stderr!r}")

    # 3. явный чужой живой X — отказ, сокет не снесён
    foreign = subprocess.Popen([str(fake_bin / "Xvfb"), ":95"], env=env)
    bad = run("claim", "--root", str(tmp / "p3"), "--key", "k3", "--explicit", "95",
              "--log", str(tmp / "x.log"))
    _lib.check("T1: занятый живой дисплей — отказ без rm сокета",
               bad.returncode == 2 and "занят живым X" in bad.stderr
               and (xunix / "X95").exists(),
               f"rc={bad.returncode}, err={bad.stderr!r}, sock={(xunix / 'X95').exists()}")
    foreign.kill()
    foreign.wait()
    (xunix / "X95").unlink(missing_ok=True)

    # 3b. аренда держится flock'ом: чужой flock не берётся
    lease90 = state / "display-leases" / f"{da['display']}.lock"
    held = subprocess.run(["flock", "-n", str(lease90), "true"],
                          capture_output=True, text=True)
    _lib.check("T1: аренда держит flock (мутация pass_fds краснеет)",
               held.returncode != 0,
               f"flock rc={held.returncode}, err={held.stderr!r}")

    # 3c. мутант без pass_fds оставляет flock свободным — тест это ловит
    mutant = tmp / "mutant.py"
    mutant.write_text(
        Path(SCRIPT).read_text(encoding="utf-8").replace(
            "pass_fds=(fd,)", "pass_fds=()"), encoding="utf-8")
    mstate = tmp / "mstate"
    menv = dict(env, DSH_1C_STATE_DIR=str(mstate),
                PYTHONPATH=str(REPO / "scripts"))
    m = subprocess.run(["python3", str(mutant), "claim", "--root", str(tmp / "m"),
                        "--key", "mk", "--log", str(tmp / "m.log")],
                       capture_output=True, text=True, env=menv)
    mnum = parse(m.stdout).get("display", "")
    mlock = Path(mstate) / "display-leases" / f"{mnum}.lock"
    mfree = subprocess.run(["flock", "-n", str(mlock), "true"],
                           capture_output=True, text=True)
    _lib.check("T1: мутант без pass_fds оставляет flock свободным",
               m.returncode == 0 and mfree.returncode == 0,
               f"rc={m.returncode}, flock={mfree.returncode}, err={mfree.stderr!r}")
    if parse(m.stdout).get("pid"):
        os.kill(int(parse(m.stdout)["pid"]), 9)

    # 3d. явный свободный номер и свой explicit
    fr = run("claim", "--root", str(tmp / "pf"), "--key", "kf",
             "--explicit", "150", "--log", str(tmp / "x.log"))
    _lib.check("T1: явный свободный номер арендуется",
               fr.returncode == 0 and parse(fr.stdout)["display"] == "150",
               f"rc={fr.returncode}, out={fr.stdout!r}, err={fr.stderr!r}")
    claims.append(int(parse(fr.stdout)["pid"]))
    own = run("claim", "--root", str(tmp / "pf"), "--key", "kf",
              "--explicit", "150", "--log", str(tmp / "x.log"))
    _lib.check("T1: свой явный номер переиспользуется",
               own.returncode == 0 and parse(own.stdout)["reused"] == "1",
               f"rc={own.returncode}, out={own.stdout!r}, err={own.stderr!r}")

    # 4. release гасит Xvfb владельца и освобождает номер
    rel = run("release", "--key", "k1")
    _lib.check("T1: release снимает аренду и гасит Xvfb",
               rel.returncode == 0 and not alive(int(da["pid"]))
               and not (state / "display-leases" / f"{da['display']}.owner").exists(),
               f"rc={rel.returncode}, out={rel.stdout!r}, alive={alive(int(da['pid']))}")
    back = run("claim", "--root", str(tmp / "p4"), "--key", "k4",
               "--log", str(tmp / "x.log"))
    _lib.check("T1: освобождённый номер выдаётся снова",
               back.returncode == 0 and parse(back.stdout)["display"] == da["display"],
               f"rc={back.returncode}, out={back.stdout!r}, err={back.stderr!r}")
    claims.append(int(parse(back.stdout)["pid"]))

    # 4b. второй стенд переживает release первого
    _lib.check("T1: release одного не трогает второй стенд",
               alive(int(db["pid"])) and (xunix / f"X{db['display']}").exists(),
               f"pid={db['pid']} alive={alive(int(db['pid']))}")

    # 4c. kill Xvfb освобождает аренду и номер выдаётся снова
    os.kill(int(parse(back.stdout)["pid"]), 9)
    import time as _time
    _time.sleep(0.5)
    redo = run("claim", "--root", str(tmp / "p5"), "--key", "k5",
               "--log", str(tmp / "x.log"))
    _lib.check("T1: после kill Xvfb номер выдаётся снова",
               redo.returncode == 0,
               f"rc={redo.returncode}, out={redo.stdout!r}, err={redo.stderr!r}")
    claims.append(int(parse(redo.stdout)["pid"]))

    # 5. двенадцать аренд — двенадцать номеров
    got = set()
    pids = []
    for i in range(12):
        r = run("claim", "--root", str(tmp / f"m{i}"), "--key", f"m{i}",
                "--log", str(tmp / "x.log"))
        if r.returncode != 0:
            break
        item = parse(r.stdout)
        got.add(int(item["display"]))
        pids.append(int(item["pid"]))
    _lib.check("T1: 12 одновременных аренд — 12 номеров",
               len(got) == 12 and 90 <= min(got) and max(got) <= 189,
               f"got={sorted(got)}")
    claims.extend(pids)

    # 6. visible из contour.local.json
    proj = tmp / "vis"
    (proj / ".dsh" / "1c").mkdir(parents=True)
    (proj / ".dsh" / "1c" / "contour.local.json").write_text(
        json.dumps({"1c": {"display": {"visible": ":0"}}}), encoding="utf-8")
    vis = run("visible", "--root", str(proj))
    _lib.check("T1: visible читает адрес из contour.local.json",
               vis.returncode == 0 and vis.stdout.strip() == "0",
               f"rc={vis.returncode}, out={vis.stdout!r}, err={vis.stderr!r}")
    empty = run("visible", "--root", str(tmp / "no-local"))
    _lib.check("T1: visible без ключа — отказ",
               empty.returncode == 2 and "1c.display.visible" in empty.stderr,
               f"rc={empty.returncode}, err={empty.stderr!r}")

    # 7. db_status показывает аренду стенда (ключ = sha1 корня)
    import hashlib
    import db_status
    os.environ["DSH_1C_STATE_DIR"] = str(state)
    root7 = tmp / "p7"
    key7 = hashlib.sha1(str(root7).encode()).hexdigest()[:8]
    r7 = run("claim", "--root", str(root7), "--key", key7,
             "--log", str(tmp / "x.log"))
    claims.append(int(parse(r7.stdout)["pid"]))
    found = db_status._display_leases(root7, "")
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        db_status._print_display(root7, "")
    line = buf.getvalue()
    _lib.check("T1: --status печатает номер, pid и корень аренды",
               found and found[0]["display"] in line and str(found[0]["pid"]) in line
               and str(root7) in line,
               f"line={line!r}, found={found}")
finally:
    for pid in claims:
        if alive(pid):
            os.kill(pid, 9)
    if state.exists():
        for owner in (state / "display-leases").glob("*.owner"):
            owner.unlink(missing_ok=True)
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)

_lib.summary()
