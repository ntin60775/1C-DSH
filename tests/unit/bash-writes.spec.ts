/**
 * Разбор bash-записи в исходники: цель через sed, перенаправление и
 * команды записи (cp/mv/install/rsync/ln/tee/truncate/touch/dd).
 *
 * Ожидания взяты из поведения эталона и спеки bash-write: разбор по
 * операндам, fail-closed на неразбираемом вызове, правка копии вне дерева.
 *
 * target: спека bash-write — разбор sed по операндам и fail-closed без
 * упоминания пути исходников.
 * @module tests/unit/bash-writes.spec
 */

import { rmSync } from 'node:fs'

import { describe, expect, it } from 'vitest'

import { bashWritesToSource } from '../../src/gates/unica-source.js'
import { BSL, createFixture } from '../helpers/fixture.js'

describe('bashWritesToSource', () => {
  const hitting = [
    `sed -i 's/a/b/' ${BSL}`,
    `sed -i -e 's/a/b/' -e 's/c/d/' ${BSL}`,
    `sed -i -f fix.sed ${BSL}`,
    `sed -ie 's/a/b/' ${BSL}`,
    `sed -ni 's/a/b/' ${BSL}`,
    `sed --in-place 's/a/b/' ${BSL}`,
    `echo x | sed -i 's/a/b/' ${BSL}`,
    'echo x >> src/cf/CommonModules/Модуль.bsl',
    'echo x > tests/epf/Тест.epf',
    'f=src/cf/CommonModules/Модуль.bsl; sed -i \'s/a/b/\' "$f"',
    "sed -i 's/a/b/ /tmp/w.bsl # src/cf/",
    `cp /tmp/w.bsl ${BSL}`,
    `cp ${BSL} src/cf/CommonModules/Копия.bsl`,
    'cp -t src/cf/CommonModules /tmp/w.bsl',
    'cp --target-directory=src/cf /tmp/w.bsl',
    'cp /tmp/w.bsl src/cf',
    `mv /tmp/w.bsl ${BSL}`,
    'install -m 644 /tmp/w.bsl src/cf/Configuration.xml',
    'echo x | tee src/cf/CommonModules/Модуль.bsl',
    'touch src/cf/__probe__.txt',
    'dd if=/tmp/w.bin of=src/cf/__probe__.bin',
    `truncate -s 0 ${BSL}`,
    'f=src/cf/CommonModules/Модуль.bsl; cp /tmp/w.bsl "$f"',
    'ln -s /tmp/w.bsl src/cf/CommonModules/Модуль.bsl',
    // цель в кавычках — та же запись, что и без них
    'echo x > "src/cf/CommonModules/Модуль.bsl"',
    "echo x >>'src/cf/CommonModules/Модуль.bsl'",
    "cat > src/cf/CommonModules/Модуль.bsl <<'MD'\nтекст\nMD",
    // тело heredoc не прячет реальную команду за ним
    "cat > /tmp/r.md <<'MD'\nтекст\nMD\necho x > src/cf/CommonModules/Модуль.bsl",
  ]

  for (const command of hitting) {
    it(`блокирует: ${command}`, () => {
      const fixture = createFixture()
      expect(bashWritesToSource(command, fixture.tree)).not.toBeNull()
      rmSync(fixture.root, { recursive: true, force: true })
    })
  }

  const passing = [
    'echo x >> build/out/log.txt',
    'cp src/cfe/Расширение/Module.bsl /tmp/w.bsl && sed -i \'s/a/b/\' /tmp/w.bsl',
    "sed -i 's/src\\/cf\\///' /tmp/w.bsl",
    'f=build/ib/x.txt; sed -i \'s/a/b/\' "$f"',
    "sed -i 's/a/b/ /tmp/w.bsl",
    'sed -i \'s/a/b/\' src/docs/readme.md',
    'cat src/cf/CommonModules/Модуль.bsl',
    // чтение исходника через sed без -i — не запись (issue 12)
    `sed -n '1,140p' ${BSL}`,
    `sed 's/a/b/' ${BSL}`,
    `f=${BSL}; sed -n '1,140p' "$f"`,
    "sed -n '1,140p' src/cfe/Расширение/Forms/Форма/Ext/Form/Module.bsl",
    // spec: docs/plans/external-epf-loop.md, «Готово» п. 5 — bash-ветка
    // читает тот же SOURCE_PREFIXES: внешние epf/erf вне гейта.
    'sed -i \'s/a/b/\' src/epf/Обработка/epf.epf',
    'echo x > src/erf/Отчёт/erf.erf',
    // Неразбираемый вызов (незакрытая кавычка) с упоминанием src/epf:
    // fail-closed legacyHit читает суженный список — упоминание внешнего
    // дерева больше не блокирует (пара к bash-unbalanced-with-src).
    "sed -i 's/a/b/ /tmp/w.bsl # src/epf/",
    `cp ${BSL} /tmp/w.bsl`,
    'cp -r src/cfe/Расширение /tmp/backup',
    `mv ${BSL} /tmp/w.bsl`,
    `cp ${BSL} /tmp/`,
    'echo x | tee /tmp/log.txt',
    'touch /tmp/probe',
    'dd if=${BSL} of=/tmp/w.bin',
    'cp /tmp/w.bsl build/out/cf/w.bsl',
    // `>` в тексте — не оператор: упоминание пути не запись (issue #6)
    "echo 'правка src/cf/Module.bsl'",
    'echo "см. src/cf/Module.bsl > см. лог отчёта"',
    // тело heredoc — данные: отчёт перечисляет команды, но ничего не пишет
    "cat > /tmp/report.md <<'MD'\necho probe > src/cf/.contour-gate-probe.txt\nMD",
    'cat > /tmp/report.md <<\'MD\'\nsrc/cf/Configuration.xml >> build/log.txt\nMD',
    "cat > /tmp/report.md <<-MD\n\t> src/cf/X.bsl\n\tMD",
    "cat <<'MD' | tee /tmp/r.md\necho > src/cf/x\nMD",
    // команды и конвейеры внутри отчёта — текст, а не вызовы
    "cat > /tmp/report.md <<'MD'\ncp /tmp/w.bsl src/cf/CommonModules/Модуль.bsl\nMD",
    "cat > /tmp/report.md <<'MD'\necho a | tee src/cf/CommonModules/Модуль.bsl\nMD",
  ]

  for (const command of passing) {
    it(`пропускает: ${command}`, () => {
      const fixture = createFixture()
      expect(bashWritesToSource(command, fixture.tree)).toBeNull()
      rmSync(fixture.root, { recursive: true, force: true })
    })
  }

  it('правка AGENTS.md через sed не считается правкой исходника', () => {
    const fixture = createFixture()
    expect(bashWritesToSource("sed -i 's/a/b/' src/cf/AGENTS.md", fixture.tree)).toBeNull()
    rmSync(fixture.root, { recursive: true, force: true })
  })
})
