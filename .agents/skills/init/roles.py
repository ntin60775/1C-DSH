# OntoShip role registry: the machine source of the role lists, in the init
# bundle.
#
# Data only, no logic. Consumers parse this file as text
# (tests/test_role_registry.py) and keep their own carriers in two-way parity:
# test tuples, the init skill's check line, the reference sections.
# Composition: the core roles are the roles init must find covered by the
# active host layout — four review roles, `critic`, `chairman`, `curator` and
# three working roles (`worker`, `mechanic`, `scout`); the review panel is a
# subset of the core. Adding a role means adding it here; the parity test names
# every missed carrier.
# Routes, levels and the validation pool are host layout data, not project
# data: `spawn_role` hands them out. Pack roles
# (reviewer-<kontur>-<aspect>) join the panel dynamically from installed-pack
# manifests and are not listed here.

CORE_ROLES = ("reviewer-spec", "reviewer-tests", "reviewer-code", "reviewer-kb", "critic",
              "chairman", "curator", "worker", "mechanic", "scout")
PANEL_ROLES = ("reviewer-spec", "reviewer-tests", "reviewer-code", "reviewer-kb")
