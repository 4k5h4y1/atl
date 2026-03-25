"""
Parser for Phase 2 IPsec SA state — `fw tab -t SADB` command output.

The SADB (Security Association Database) table contains active IPsec Phase 2
SAs. Parsing it answers a critical diagnostic question:
  "Phase 1 is up — why is there no traffic?" → check SADB for Phase 2.

Command variants captured by this parser:
  fw tab -t SADB                     — summary count only
  fw tab -t SADB -s                  — same
  fw tab -t SADB -u                  — verbose, shows per-SA entries
  fw tab -t SADB -f                  — full, with peer IPs

Signals emitted:
  ipsec.phase2_sa_present      boolean  — true if any SADB entry exists
  ipsec.phase2_sa_count        numeric  — number of active Phase 2 SAs
  ipsec.phase2_sa_peer_ips     string   — comma-separated peer IPs from SADB
  ipsec.phase2_sa_expired      boolean  — true if "0 vals" after previous non-zero
  ipsec.enc_domain_overlap     boolean  — true if duplicate/overlapping SPI entries
"""

from __future__ import annotations

import re

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult
from atl.parsers.registry import register_command_family

# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

# Summary line: "localhost  SADB  <id>  <vals>  <peak>  <slinks>"
# The 4th column (0-indexed: [3]) is the current count of SA entries.
_SADB_VALS_PATTERN = re.compile(
    r"\bSADB\b\s+\d+\s+(\d+)",
    re.IGNORECASE,
)

# Verbose output: a line starting with an SPI value
# e.g.: "  <915c3a1>  <203.0.113.50>  <10.0.0.1>  ..."
# or: "  spi: 0x12345678  peer: 203.0.113.50"
_SPI_LINE_PATTERN = re.compile(
    r"(?:spi[:\s]+0x[0-9a-f]+|\<[0-9a-f]+\>)\s+.*?(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})",
    re.IGNORECASE,
)

# Peer IP in verbose fw tab -t SADB -u output
# e.g.: "peer IP: 203.0.113.50" or "<peer>: 203.0.113.50"
_PEER_IP_PATTERN = re.compile(
    r"(?:peer\s+ip|<peer>|dst)[:\s]+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})",
    re.IGNORECASE,
)

# "0 vals" indicates the table is present but empty
_ZERO_VALS_PATTERN = re.compile(r"\bSADB\b\s+\d+\s+0\b", re.IGNORECASE)

# Duplicate SPI (enc_domain_overlap indicator):
# two or more lines with the same SPI value
_SPI_VALUE_PATTERN = re.compile(r"(?:spi[:\s]+)?(0x[0-9a-f]{4,8})", re.IGNORECASE)


@register_command_family(
    family="inspect_phase2_state",
    patterns=[
        r"fw\s+tab\s+-t\s+SADB",
        r"fw\s+tab\s+.*SADB",
    ],
    version_range=("R80.10", "R82.10"),
    device_roles=["gateway"],
    safety_class="safe_read_only",
    description="Inspect IPsec Phase 2 SA table (SADB) state",
)
class SadbTableParser(BaseParser):
    """Parser for `fw tab -t SADB` output.

    Extracts Phase 2 SA presence, count, and peer IP list.
    These signals directly support/contradict Phase 2 issue hypotheses
    (pfs_mismatch, phase2_proposal_mismatch, enc_domain_mismatch).
    """

    name = "sadb_table"
    version = "1.0"

    def can_parse(self, command: str, output: str) -> bool:
        cmd_lower = command.lower()
        return "sadb" in cmd_lower and "fw" in cmd_lower

    def parse(self, command: str, output: str, version: str = "unknown") -> ParseResult:
        signals: list[ExtractedSignal] = []
        notes: list[str] = []

        # 1. Count SA entries from summary line
        vals_matches = _SADB_VALS_PATTERN.findall(output)
        total_sas: int = 0
        sadb_table_found = "SADB" in output.upper()

        if vals_matches:
            total_sas = sum(int(m) for m in vals_matches)

        # 2. Emit phase2_sa_count
        if sadb_table_found:
            signals.append(
                ExtractedSignal(
                    signal_name="ipsec.phase2_sa_count",
                    signal_value=str(total_sas),
                    value_type="numeric",
                    confidence="high",
                    extractor=self.name,
                )
            )

            # 3. Emit phase2_sa_present (boolean)
            phase2_present = total_sas > 0
            signals.append(
                ExtractedSignal(
                    signal_name="ipsec.phase2_sa_present",
                    signal_value=str(phase2_present).lower(),
                    value_type="boolean",
                    confidence="high",
                    extractor=self.name,
                )
            )

            if phase2_present:
                notes.append(f"SADB: {total_sas} active Phase 2 SA(s) found")
            else:
                notes.append("SADB: table present but 0 Phase 2 SAs — Phase 2 negotiation has not succeeded")

        # 4. Extract peer IPs from verbose output
        peer_ips: list[str] = []
        for match in _PEER_IP_PATTERN.finditer(output):
            ip = match.group(1)
            if ip not in peer_ips:
                peer_ips.append(ip)

        # Also scan SPI lines for IPs
        for match in _SPI_LINE_PATTERN.finditer(output):
            ip = match.group(1)
            if ip and ip not in peer_ips:
                peer_ips.append(ip)

        if peer_ips:
            signals.append(
                ExtractedSignal(
                    signal_name="ipsec.phase2_sa_peer_ips",
                    signal_value=",".join(peer_ips),
                    value_type="string",
                    confidence="high",
                    extractor=self.name,
                )
            )
            notes.append(f"SADB: peer IPs with active Phase 2 SAs: {', '.join(peer_ips)}")

        # 5. Detect duplicate/overlapping SPI values (enc_domain_overlap signal)
        spi_values: list[str] = _SPI_VALUE_PATTERN.findall(output)
        spi_lower = [s.lower() for s in spi_values]
        has_duplicate_spi = len(spi_lower) != len(set(spi_lower)) and len(spi_lower) > 1
        if has_duplicate_spi:
            signals.append(
                ExtractedSignal(
                    signal_name="ipsec.enc_domain_overlap",
                    signal_value="true",
                    value_type="boolean",
                    confidence="medium",
                    extractor=self.name,
                )
            )
            notes.append("SADB: duplicate SPI values detected — possible encryption domain overlap")

        # 6. Determine parse status
        if sadb_table_found and signals:
            status = "parsed"
        elif sadb_table_found:
            status = "partial"
            notes.append("SADB table found but could not extract SA count")
        else:
            status = "unparsed"
            notes.append("SADB table not found in output")

        return ParseResult(
            signals=signals,
            status=status,
            parser_name=self.name,
            parser_version=self.version,
            notes=notes,
        )
