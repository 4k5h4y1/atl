"""Tests for atl.ingestion.segmenter.TranscriptSegmenter."""

import textwrap

import pytest

from atl.ingestion.segmenter import RawTurn, TranscriptSegmenter


# ---------------------------------------------------------------------------
# Sample transcript from the project spec
# ---------------------------------------------------------------------------

SAMPLE_TRANSCRIPT = textwrap.dedent("""\
    [Expert@GW01:0]# cpstat os -f multi_cpu
    CPU    User(%)  System(%)  Idle(%)  Usage(%)
      0       12        8        80       20
      1       15        6        79       21

    [Expert@GW01:0]# fw tab -t IKE_SA_table -s
    HOST            NAME                         ID     #VALS  #PEAK  #SLINKS
    localhost       IKE_SA_table                 8171     0       2      0

    [Expert@GW01:0]# vpn tu tlist
    **********     Tunnels Information Start     **********

    No tunnels found for peer 10.1.1.1

    **********     Tunnels Information End     **********

    [Expert@GW01:0]# grep -i "NO_PROPOSAL" $FWDIR/log/iked.elg | tail -5
    2024-03-15 10:23:45 IKE: peer 10.1.1.1: Phase 1 - Received notification: NO_PROPOSAL_CHOSEN
    2024-03-15 10:24:15 IKE: peer 10.1.1.1: Phase 1 - Received notification: NO_PROPOSAL_CHOSEN
    2024-03-15 10:25:45 IKE: peer 10.1.1.1: Phase 1 - Received notification: NO_PROPOSAL_CHOSEN

    [Expert@GW01:0]# vpn debug trunc
    ...
    IKE: New Phase 1 - Initiator. Peer: 10.1.1.1
    IKE: My proposal: AES-256/SHA256/DH14/PSK/28800
    IKE: Peer responded: NO_PROPOSAL_CHOSEN
    IKE: Phase 1 negotiation with 10.1.1.1 failed
    ...
""")


@pytest.fixture()
def segmenter() -> TranscriptSegmenter:
    return TranscriptSegmenter()


@pytest.fixture()
def sample_turns(segmenter: TranscriptSegmenter) -> list[RawTurn]:
    return segmenter.segment(SAMPLE_TRANSCRIPT)


# ---------------------------------------------------------------------------
# Basic turn count and structure
# ---------------------------------------------------------------------------

class TestSampleTranscript:
    def test_produces_five_turns(self, sample_turns: list[RawTurn]) -> None:
        assert len(sample_turns) == 5

    def test_all_turns_gateway_role(self, sample_turns: list[RawTurn]) -> None:
        for turn in sample_turns:
            assert turn.device_role == "gateway", (
                f"Turn {turn.sequence_number} has role {turn.device_role!r}"
            )

    def test_all_turns_have_gw01_hostname(self, sample_turns: list[RawTurn]) -> None:
        for turn in sample_turns:
            assert turn.host_identifier == "GW01", (
                f"Turn {turn.sequence_number} has host {turn.host_identifier!r}"
            )

    def test_sequence_numbers_are_one_indexed(self, sample_turns: list[RawTurn]) -> None:
        numbers = [t.sequence_number for t in sample_turns]
        assert numbers == [1, 2, 3, 4, 5]

    def test_first_command(self, sample_turns: list[RawTurn]) -> None:
        assert sample_turns[0].raw_command == "cpstat os -f multi_cpu"

    def test_second_command(self, sample_turns: list[RawTurn]) -> None:
        assert sample_turns[1].raw_command == "fw tab -t IKE_SA_table -s"

    def test_third_command(self, sample_turns: list[RawTurn]) -> None:
        assert sample_turns[2].raw_command == "vpn tu tlist"

    def test_peer_ip_in_third_output(self, sample_turns: list[RawTurn]) -> None:
        assert "10.1.1.1" in sample_turns[2].raw_output

    def test_prompt_matched_expert(self, sample_turns: list[RawTurn]) -> None:
        for turn in sample_turns:
            assert "Expert" in turn.prompt_matched


# ---------------------------------------------------------------------------
# Expert@ prompt detection
# ---------------------------------------------------------------------------

class TestExpertPromptDetection:
    def test_expert_prompt_basic(self, segmenter: TranscriptSegmenter) -> None:
        text = "[Expert@FW-A:0]# fw ver\nR81.10\n"
        turns = segmenter.segment(text)
        assert len(turns) == 1
        assert turns[0].device_role == "gateway"

    def test_expert_prompt_no_slot_number(self, segmenter: TranscriptSegmenter) -> None:
        # Pattern allows optional :N slot
        text = "[Expert@FW-A]# fw ver\nR81.10\n"
        turns = segmenter.segment(text)
        assert len(turns) == 1
        assert turns[0].device_role == "gateway"

    def test_expert_prompt_hostname_extracted(self, segmenter: TranscriptSegmenter) -> None:
        text = "[Expert@Checkpoint-GW:1]# show version\nR81\n"
        turns = segmenter.segment(text)
        assert turns[0].host_identifier == "Checkpoint-GW"

    def test_expert_prompt_command_stripped(self, segmenter: TranscriptSegmenter) -> None:
        text = "[Expert@GW01:0]# show interface all\noutput here\n"
        turns = segmenter.segment(text)
        assert turns[0].raw_command == "show interface all"

    def test_expert_output_captured(self, segmenter: TranscriptSegmenter) -> None:
        text = "[Expert@GW01:0]# fw ver\nThis is R81.10\n"
        turns = segmenter.segment(text)
        assert "This is R81.10" in turns[0].raw_output


# ---------------------------------------------------------------------------
# Admin@ prompt detection
# ---------------------------------------------------------------------------

class TestAdminPromptDetection:
    def test_admin_prompt_device_role(self, segmenter: TranscriptSegmenter) -> None:
        text = "[admin@mgmt-server:0]# show version\nR81.10\n"
        turns = segmenter.segment(text)
        assert len(turns) == 1
        assert turns[0].device_role == "gateway"

    def test_admin_prompt_hostname(self, segmenter: TranscriptSegmenter) -> None:
        text = "[admin@mgmt-server:0]# show version\n"
        turns = segmenter.segment(text)
        assert turns[0].host_identifier == "mgmt-server"

    def test_admin_prompt_command(self, segmenter: TranscriptSegmenter) -> None:
        text = "[admin@gw01:0]# cpinfo -y all\noutput\n"
        turns = segmenter.segment(text)
        assert turns[0].raw_command == "cpinfo -y all"


# ---------------------------------------------------------------------------
# Multi-turn segmentation
# ---------------------------------------------------------------------------

class TestMultiTurnSegmentation:
    def test_two_turns_produced(self, segmenter: TranscriptSegmenter) -> None:
        text = (
            "[Expert@GW01:0]# cmd1\nout1\n"
            "[Expert@GW01:0]# cmd2\nout2\n"
        )
        turns = segmenter.segment(text)
        assert len(turns) == 2

    def test_output_not_bled_into_next_turn(self, segmenter: TranscriptSegmenter) -> None:
        text = (
            "[Expert@GW01:0]# cmd1\noutput of cmd1\n"
            "[Expert@GW01:0]# cmd2\noutput of cmd2\n"
        )
        turns = segmenter.segment(text)
        assert "output of cmd1" in turns[0].raw_output
        assert "output of cmd1" not in turns[1].raw_output
        assert "output of cmd2" in turns[1].raw_output

    def test_preamble_before_first_prompt_ignored(self, segmenter: TranscriptSegmenter) -> None:
        text = (
            "Welcome banner\n"
            "Last login: Mon Mar 14 10:00:00 2026\n"
            "[Expert@GW01:0]# fw ver\nR81.10\n"
        )
        turns = segmenter.segment(text)
        assert len(turns) == 1
        assert "Welcome banner" not in turns[0].raw_command
        assert "Welcome banner" not in turns[0].raw_output

    def test_sequence_numbers_monotonically_increase(self, segmenter: TranscriptSegmenter) -> None:
        text = (
            "[Expert@GW01:0]# a\nout\n"
            "[Expert@GW01:0]# b\nout\n"
            "[Expert@GW01:0]# c\nout\n"
        )
        turns = segmenter.segment(text)
        assert [t.sequence_number for t in turns] == [1, 2, 3]

    def test_empty_transcript_returns_no_turns(self, segmenter: TranscriptSegmenter) -> None:
        turns = segmenter.segment("")
        assert turns == []

    def test_preamble_only_returns_no_turns(self, segmenter: TranscriptSegmenter) -> None:
        turns = segmenter.segment("just a banner\nno prompts here\n")
        assert turns == []


# ---------------------------------------------------------------------------
# Device role assignment
# ---------------------------------------------------------------------------

class TestDeviceRoleAssignment:
    def test_expert_role_is_gateway(self, segmenter: TranscriptSegmenter) -> None:
        text = "[Expert@GW01:0]# cmd\n"
        turns = segmenter.segment(text)
        assert turns[0].device_role == "gateway"

    def test_admin_role_is_gateway(self, segmenter: TranscriptSegmenter) -> None:
        text = "[admin@GW01:0]# cmd\n"
        turns = segmenter.segment(text)
        assert turns[0].device_role == "gateway"

    def test_smartconsole_role_is_management(self, segmenter: TranscriptSegmenter) -> None:
        text = "SmartConsole> show gateways\nresult\n"
        turns = segmenter.segment(text)
        assert turns[0].device_role == "management"

    def test_mds_role_is_management(self, segmenter: TranscriptSegmenter) -> None:
        text = "MDS> show domains\nresult\n"
        turns = segmenter.segment(text)
        assert turns[0].device_role == "management"

    def test_fw_prompt_role_is_gateway(self, segmenter: TranscriptSegmenter) -> None:
        text = "FW> fw ver\nresult\n"
        turns = segmenter.segment(text)
        assert turns[0].device_role == "gateway"

    def test_generic_hash_prompt_role_is_unknown(self, segmenter: TranscriptSegmenter) -> None:
        text = "RouterA# show ip route\nresult\n"
        turns = segmenter.segment(text)
        assert turns[0].device_role == "unknown"


# ---------------------------------------------------------------------------
# Hostname extraction
# ---------------------------------------------------------------------------

class TestHostnameExtraction:
    def test_expert_hostname(self, segmenter: TranscriptSegmenter) -> None:
        text = "[Expert@my-gw-123:0]# cmd\n"
        turns = segmenter.segment(text)
        assert turns[0].host_identifier == "my-gw-123"

    def test_admin_hostname(self, segmenter: TranscriptSegmenter) -> None:
        text = "[admin@smart-mgmt:0]# cmd\n"
        turns = segmenter.segment(text)
        assert turns[0].host_identifier == "smart-mgmt"

    def test_generic_hash_prompt_hostname(self, segmenter: TranscriptSegmenter) -> None:
        text = "CoreRouter# show version\n"
        turns = segmenter.segment(text)
        assert turns[0].host_identifier == "CoreRouter"

    def test_fw_prompt_no_hostname(self, segmenter: TranscriptSegmenter) -> None:
        # FW> has no capture group — host_identifier should be None
        text = "FW> fw ver\n"
        turns = segmenter.segment(text)
        assert turns[0].host_identifier is None

    def test_smartconsole_no_hostname(self, segmenter: TranscriptSegmenter) -> None:
        text = "SmartConsole> list\n"
        turns = segmenter.segment(text)
        assert turns[0].host_identifier is None
