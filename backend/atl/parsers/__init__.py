"""ATL parsers package.

Importing this package registers all command-family parsers with ParserRegistry
via their @register_command_family decorators (which run at import time).
"""

# Import all parser modules so their decorators execute and populate the registry.
from atl.parsers import (  # noqa: F401
    cpview,
    fw_monitor,
    ike_debug_log,
    ike_sa_table,
    ikev2_debug,
    route_table,
    sadb_table,
    vpn_debug_trunc,
    vpn_tu_tlist,
    zdebug_drop,
)
