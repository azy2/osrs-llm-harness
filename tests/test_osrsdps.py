"""Tests for osrsdps — the DPS-calc sidecar client.

Requires dps_calc/sidecar.bundle.mjs (build with dps_calc/build.py, or the
build.sh wrapper) and node on PATH. Known values are pinned against the calc
repo's own test suite (src/tests/calc/BasicRolls.test.ts).
"""

import shutil

import pytest

from osrsdps import DpsClient, DpsError

pytestmark = pytest.mark.skipif(
    not shutil.which("node"),
    reason="node not on PATH (enter the dev shell)",
)


@pytest.fixture(scope="module")
def dps():
    with DpsClient() as c:
        yield c


class TestProtocol:
    def test_ping(self, dps):
        r = dps.ping()
        assert r["status"] == "pong"
        assert "calcRev" in r

    def test_lookup_equipment(self, dps):
        matches = dps.lookup_equipment("abyssal whip")
        names = [m["name"] for m in matches]
        assert "Abyssal whip" in names
        assert all(m["slot"] == "weapon" for m in matches)

    def test_lookup_equipment_exposes_exact_input_and_fuzzy_search(self, dps):
        matches = dps.lookup_equipment("mixed hide chap")
        legs = next(m for m in matches if m["name"] == "Mixed hide legs")
        assert legs["slot"] == "legs"
        assert legs["input"] == {"id": 29283}
        assert "displayName" in legs

    def test_resolve_equipment_discovery(self, dps):
        resolved = dps.resolve_equipment([
            "Hunters' sunlight crossbow", "Sunlight antler bolts", "Amulet of glory (3)"
        ])
        assert resolved["equipment"]["neck"]["version"] == "3"
        assert resolved["equipment"]["weapon"]["id"] == 28869
        assert resolved["style"]["name"] == "Rapid"
        assert "Accurate" in resolved["availableStyles"]

    def test_lookup_monster(self, dps):
        matches = dps.lookup_monster("vorkath")
        assert any(m["name"] == "Vorkath" for m in matches)

    def test_unknown_equipment_raises(self, dps):
        with pytest.raises(DpsError, match="No equipment found"):
            dps.dps("Abyssal demon", equipment={"weapon": "Banana sword"})

    def test_unknown_slot_raises(self, dps):
        with pytest.raises(DpsError, match="Unknown equipment slot"):
            dps.dps("Abyssal demon", equipment={"earring": "Abyssal whip"})

    def test_client_recovers_from_dead_process(self, dps):
        dps._proc.kill()
        r = dps.ping()
        assert r["status"] == "pong"

    def test_idle_timeout_self_exit_and_respawn(self):
        import time
        with DpsClient(idle_ms=600) as c:
            assert c.ping()["status"] == "pong"
            time.sleep(1.5)
            assert c._proc.poll() is not None  # sidecar self-terminated
            assert c.ping()["status"] == "pong"  # transparently respawned

    def test_one_shot_mode(self):
        with DpsClient(persistent=False) as c:
            assert c.ping()["status"] == "pong"
            assert c._proc is None  # killed immediately after the call
            r = c.dps("Abyssal demon", equipment={"weapon": "Abyssal whip"})
            assert r["dps"] > 0
            assert c._proc is None

    def test_process_dies_with_parent(self):
        """The sidecar never outlives its parent: stdin EOF exits it."""
        import subprocess, sys, time
        from osrsdps._platform import pid_alive
        p = subprocess.Popen(
            [sys.executable, "-c",
             "from osrsdps import DpsClient; c = DpsClient(); c.ping(); "
             "print(c._proc.pid, flush=True)"],
            stdout=subprocess.PIPE, text=True)
        child_pid = int(p.stdout.readline().strip())
        p.wait()  # parent exits without close()
        # The orphaned sidecar exits once it notices stdin EOF; give it a moment.
        # pid_alive() is the cross-platform liveness check from the OS interface
        # (POSIX os.kill(pid, 0) / Windows OpenProcess) — no os.kill/ProcessLookupError
        # assumptions here.
        deadline = time.time() + 10
        while time.time() < deadline and pid_alive(child_pid):
            time.sleep(0.1)
        assert not pid_alive(child_pid)


class TestKnownValues:
    """Pinned against vendor/osrs-dps-calc/src/tests/calc/BasicRolls.test.ts."""

    def test_whip_l1(self, dps):
        r = dps.dps("Abyssal demon", skills={"atk": 1, "str": 1},
                    equipment={"weapon": "Abyssal whip"})
        assert r["maxAttackRoll"] == 1752
        assert r["maxHit"] == 2

    def test_whip_l99(self, dps):
        r = dps.dps("Abyssal demon", skills={"atk": 99, "str": 99},
                    equipment={"weapon": "Abyssal whip"})
        assert r["maxAttackRoll"] == 16060
        assert r["maxHit"] == 24

    def test_bow_of_faerdhinen_l99(self, dps):
        # This vendor-pinned value is for Accurate; the public default is Rapid.
        r = dps.dps("Abyssal demon", skills={"ranged": 99}, style="accurate",
                    equipment={"weapon": "Bow of faerdhinen"})
        assert r["maxAttackRoll"] == 21120
        assert r["maxHit"] == 29

    def test_trident_l99(self, dps):
        r = dps.dps("Abyssal demon", skills={"magic": 99},
                    equipment={"weapon": "Trident of the seas"})
        assert r["maxAttackRoll"] == 8690
        assert r["maxHit"] == 28


class TestFeatures:
    def test_prayer_and_potion_raise_dps(self, dps):
        base = dps.dps("Abyssal demon", skills={"atk": 80, "str": 82},
                       equipment={"weapon": "Abyssal whip"})
        piety = dps.dps("Abyssal demon", skills={"atk": 80, "str": 82},
                        prayers=["piety"], equipment={"weapon": "Abyssal whip"})
        potted = dps.dps("Abyssal demon", skills={"atk": 80, "str": 82},
                         prayers=["piety"], potions=["super combat"],
                         equipment={"weapon": "Abyssal whip"})
        assert piety["dps"] > base["dps"]
        assert potted["dps"] > piety["dps"]
        assert potted["maxHit"] > base["maxHit"]

    def test_versioned_items_canonicalize(self, dps):
        # Fighter torso (Broken/Locked/Normal), Verac's plateskirt (0..100/Undamaged)
        r = dps.dps("Abyssal demon", skills={"atk": 80, "str": 82},
                    equipment={"weapon": "Abyssal whip", "body": "Fighter torso",
                               "legs": "Verac's plateskirt"})
        assert r["dps"] > 0

    def test_human_slot_aliases_and_name_correction(self, dps):
        r = dps.dps("Abyssal demon", equipment={
            "weapon": "Abyssal whip",
            "torso": "Fighter torso",
            "amulet": "Amulet of glory",
            "chaps": "Mixed hide chaps",
        })
        assert r["resolvedEquipment"]["neck"]["name"] == "Amulet of glory"
        assert r["resolvedEquipment"]["legs"]["name"] == "Mixed hide legs"

    def test_identical_charge_versions_auto_resolve(self, dps):
        r = dps.dps("Abyssal demon", equipment={
            "head": "Black mask (i)", "neck": "Amulet of glory",
        })
        assert r["resolvedEquipment"]["head"]["id"] == 11774
        assert r["resolvedEquipment"]["neck"]["id"] == 1704

    def test_ranged_defaults_rapid_and_can_override(self, dps):
        gear = {"weapon": "Hunters' sunlight crossbow", "ammo": "Sunlight antler bolts"}
        rapid = dps.dps("Abyssal demon", equipment=gear)
        accurate = dps.dps("Abyssal demon", equipment=gear, style="accurate")
        assert rapid["combatStyle"]["name"] == "Rapid"
        assert rapid["attackSpeedTicks"] == 3
        assert accurate["combatStyle"]["name"] == "Accurate"
        assert accurate["attackSpeedTicks"] == 4

    def test_manual_spell_selects_magic_cast_and_applies_demonbane_buffs(self, dps):
        gear = {"weapon": "Master wand"}
        base = dps.dps("Hellhound#Level 122", equipment=gear,
                       skills={"magic": 99}, spell="Dark demonbane",
                       buffs={"onSlayerTask": True})
        marked = dps.dps("Hellhound#Level 122", equipment=gear,
                         skills={"magic": 99}, spell="Dark demonbane",
                         buffs={"onSlayerTask": True,
                                "markOfDarknessSpell": True})

        assert base["spell"] == "Dark Demonbane"
        assert base["combatStyle"] == {
            "name": "Spell", "type": "magic", "stance": "Manual Cast"
        }
        assert base["attackSpeedTicks"] == 5
        # The current Master wand contributes its 10% magic damage bonus.
        assert base["maxHit"] == 33
        assert marked["maxHit"] > base["maxHit"]
        assert marked["dps"] > base["dps"]

    def test_explicit_autocast_style_is_not_defensive_autocast(self, dps):
        r = dps.dps("Abyssal demon", equipment={"weapon": "Master wand"},
                    spell="Fire surge", style="autocast")
        assert r["combatStyle"]["stance"] == "Autocast"
        assert r["attackSpeedTicks"] == 5

    def test_slayer_helm_on_task(self, dps):
        off = dps.dps("Abyssal demon", equipment={"weapon": "Abyssal whip",
                                                  "head": "Slayer helmet (i)"})
        on = dps.dps("Abyssal demon", equipment={"weapon": "Abyssal whip",
                                                 "head": "Slayer helmet (i)"},
                     buffs={"onSlayerTask": True})
        assert on["dps"] > off["dps"]

    def test_monster_name_version_syntax(self, dps):
        r = dps.dps("Abyssal demon#Standard", equipment={"weapon": "Abyssal whip"})
        assert r["dps"] > 0

    def test_reverse(self, dps):
        r = dps.reverse({"skills": {"def": 75, "hp": 80},
                         "equipment": {"body": "Fighter torso"}},
                        {"name": "Abyssal demon"})
        row = r["results"][0]
        assert row["npcMaxHit"] > 0
        assert 0 < row["npcAccuracy"] < 1
        assert row["npcDps"] > 0

    def test_ttk_distribution(self, dps):
        r = dps.ttk({"skills": {"atk": 80, "str": 82}, "prayers": ["piety"],
                     "equipment": {"weapon": "Abyssal whip"}},
                    {"name": "Abyssal demon"})
        row = r["results"][0]
        total_p = sum(row["ttkDistSeconds"].values())
        assert abs(total_p - 1.0) < 0.01
        assert row["ttkSecondsExpected"] > 0

    def test_monster_hp_defaults_to_max_not_150_seed(self, dps):
        """Regression for the sidecar's defeated monsterCurrentHp fallback.

        INITIAL_MONSTER_INPUTS seeds monsterCurrentHp=150 (a UI placeholder),
        and buildMonster's truthy `||` fallback never reached monster.skills.hp
        — so every monster above 150 HP was TTK'd as if it had 150 HP. The fix
        defaults to monster.skills.hp; explicit partial-HP inputs still override.
        """
        # Mutated Bloodveld: 170 HP in vendored data (id 7276, skills.hp=170).
        resp = dps.ttk({"skills": {"ranged": 70},
                        "equipment": {"weapon": "Hunters' sunlight crossbow",
                                      "ammo": "Sunlight antler bolts"}},
                       {"name": "Mutated bloodveld"})
        assert resp["monster"]["hp"] == 170          # was 150 before the fix
        # Second >150 HP monster proves generality (Vorkath: 460 HP).
        assert dps.ttk({"skills": {"ranged": 70},
                         "equipment": {"weapon": "Hunters' sunlight crossbow"}},
                        {"name": "Vorkath"})["monster"]["hp"] == 460

        gear = {"weapon": "Hunters' sunlight crossbow", "ammo": "Sunlight antler bolts",
                "head": {"name": "Black mask (i)", "version": "(10)"},
                "body": "Black d'hide body", "legs": "Black d'hide chaps",
                "hands": "Barrows gloves", "feet": "Mixed hide boots",
                "neck": {"name": "Amulet of glory", "version": "1"},
                "cape": "Ava's accumulator"}
        default = dps.dps("Mutated bloodveld", skills={"ranged": 70},
                          equipment=gear, style="rapid", buffs={"onSlayerTask": True})
        at_max = dps.dps({"name": "Mutated bloodveld",
                          "inputs": {"monsterCurrentHp": 170}},
                         skills={"ranged": 70}, equipment=gear, style="rapid",
                         buffs={"onSlayerTask": True})
        at_150 = dps.dps({"name": "Mutated bloodveld",
                          "inputs": {"monsterCurrentHp": 150}},
                         skills={"ranged": 70}, equipment=gear, style="rapid",
                         buffs={"onSlayerTask": True})
        at_50 = dps.dps({"name": "Mutated bloodveld",
                         "inputs": {"monsterCurrentHp": 50}},
                        skills={"ranged": 70}, equipment=gear, style="rapid",
                        buffs={"onSlayerTask": True})
        # Default == explicit-max (the fix), and 170-HP kill is slower than 150.
        assert default["ttkSeconds"] == pytest.approx(at_max["ttkSeconds"], rel=1e-6)
        assert default["ttkSeconds"] > at_150["ttkSeconds"]
        # Partial-HP input still respected.
        assert at_50["ttkSeconds"] < at_150["ttkSeconds"]
        # HP-independent fields identical across all HP inputs.
        for f in ("dps", "accuracy", "maxHit"):
            assert default[f] == pytest.approx(at_max[f]) == pytest.approx(at_150[f])

    def test_compare_sweep(self, dps):
        r = dps.compare("player_strength_level", "player_dps",
                        {"skills": {"atk": 99}, "equipment": {"weapon": "Abyssal whip"}},
                        {"name": "Abyssal demon"})
        assert len(r["entries"]) > 10
        # Entries are {name: xValue, "<loadout>": yValue}; DPS non-decreasing in str
        ys = [float(e["Loadout 1"]) for e in r["entries"]]
        assert ys == sorted(ys)

    def test_include_details(self, dps):
        r = dps.dps("Abyssal demon", equipment={"weapon": "Abyssal whip"},
                    include={"details": True})
        assert "details" in r
        assert len(r["details"]) > 0

    def test_summary(self, dps):
        r = dps.dps("Abyssal demon", equipment={"weapon": "Abyssal whip"})
        s = DpsClient.summary(r)
        assert "max hit" in s and "DPS" in s


class TestGimIntegration:
    def test_from_gim_live(self, dps):
        """Live GIM skills flow into the calc (network)."""
        r = dps.from_gim("Abyssal demon", equipment={"weapon": "Abyssal whip"})
        assert r["dps"] > 0
        assert r["maxHit"] > 0

    def test_from_gim_uses_exact_worn_ids_by_default(self, dps):
        r = dps.from_gim("Abyssal demon")
        assert r["resolvedEquipment"]
        assert all(item["id"] > 0 for item in r["resolvedEquipment"].values())
