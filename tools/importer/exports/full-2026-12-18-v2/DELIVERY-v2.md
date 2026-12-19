# photracs full export — v2 (18.12.2026)

Replaces only `companies.yaml` and `brands.yaml`; the other 12 files are unchanged from v1 (02:57).
v1 copies of the two files are kept in `../full-v1/`.

## brands.yaml: 1 → 5 records
v1 collected the brand relations but did not write them out. v2:
- brand:contax: OWNER carl-zeiss-oberkochen (from 1974, earlier ownership not exported), LICENCE yashica 1974–1983
- brand:kodak: OWNER kodak (from 1892), LICENCE jk-imaging from 2013
- brand:miranda: OWNER miranda 1957–1976; note about the Dixons/Cosina use from 1985
- brand:rollei: OWNER rollei (from 1920), LICENCE mint from 2024
- brand:voigtlaender: unchanged
The other 6 brand relations were only rebadging (OEM). They are now CONTRACT relations in companies.yaml,
from client to builder: wittnauer → braun, sears → usc, kmart → ricoh, kmart → petri, bell-international → kowa, promaster → chinon.

## companies.yaml: relation direction
New top-level field `relation_direction`. The record holding a relation is always the acting party:
TAKEOVER buyer → bought, SPIN_OFF parent → new firm, CONTRACT client → supplier/builder,
DISTRIBUTION distributor → maker. MERGER and PARTNER have no direction.
The source stored 85 relations the other way round; they were moved to the other side and identical duplicates were dropped.
The total is now 227 companies (17 records added to hold the moved relations, 1 key-only record dropped) and 313 relations.

Checks: validator 0 errors (same 2 accepted warnings), cross-check 0 dangling references.
