# -*- coding: utf-8 -*-
"""Full English editions of the 3 core workspaces and 5 handcrafted flagship campaigns."""
from __future__ import annotations

import copy
import time
from typing import Any, Dict, List

from backend.config import (
    DEFAULT_FAST_TRPG_SYSTEM_PROMPT_EN,
    DEFAULT_GLOBAL_SYSTEM_PROTOCOL_PROMPT_EN,
    DEFAULT_UI_MODULES_EN,
    normalize_project_schema,
)
from backend.content.swat2_preset_en import build_swat2_campaign_en
from backend.trpg.setup_deck import build_fast_trpg_setup_deck_en


def _wb(
    idx: int,
    name: str,
    keys: List[str],
    content: str,
    *,
    constant: bool = False,
    group: str = "Core Worldview",
    sec: List[str] | None = None,
) -> Dict[str, Any]:
    return {
        "id": f"wb_seed_{idx}",
        "name": name,
        "group": group,
        "enabled": True,
        "enable": True,
        "constant": constant,
        "keys": keys,
        "secondary_keys": sec or [],
        "selective": bool(sec),
        "match_type": "OR",
        "key_region": 6,
        "value_region": "System",
        "sort": idx * 10,
        "depth": 5,
        "probability": 100,
        "content": content,
        "value": content,
    }


def _build_default_projects_en() -> Dict[str, Dict[str, Any]]:
    now = time.time()
    fast_og = [
        {
            "id": "og_fast_ash",
            "title": "Saintess in the Alley",
            "content": "Rain-lashed steam undercity at night. I am a disgraced, wounded knight who stumbles upon a drenched silver-haired novice saintess hunted by Church inquisitors in a clocktower alley. Begin Scene 1 directly.",
        },
        {
            "id": "og_fast_fog",
            "title": "Stalled Clocks of Fogport",
            "content": "November 1926, an isolated island fishing town swallowed by sea mist. Carrying a brass kerosene lantern, I push open the watchmaker's iron gate. Embers still glow in the hearth, yet every clock inside is frozen at 00:07. Start the mystery investigation.",
        },
        {
            "id": "og_fast_xianxia",
            "title": "Demon Mole in Taixu Sect",
            "content": "I am a sleeper agent planted inside the righteous Taixu Sword Pavilion. Tonight I sneak onto the forbidden ninth-floor archive to steal the Sect Sword Seal—only to find my aloof Grandmaster polishing her blade alone under the moon.",
        },
        {
            "id": "og_fast_sandbox",
            "title": "Free Sandbox",
            "isSandbox": True,
            "content": "Launch a free-form sandbox TRPG session: open a high-tension first scene dynamically tailored to my character card or opening prompt.",
        },
    ]

    proj_fast = normalize_project_schema(
        {
            "id": "proj_fast_trpg",
            "name": "Quick TRPG",
            "category": "Quick TRPG",
            "description": "Low-latency lightweight TRPG: narrative prose + collapsed memory + quick choices.",
            "simple_mode": True,
            "cot_enabled": False,
            "status_panel_enabled": False,
            "ruleset": "d20",
            "system_prompt": DEFAULT_FAST_TRPG_SYSTEM_PROMPT_EN,
            "opening_greetings": fast_og,
            "guided_meta": {"skip_auto_opening": True, "setup_deck": "fast_trpg"},
            "setup_deck": build_fast_trpg_setup_deck_en(),
            "max_context_turns": 16,
            "user_customized": False,
            "created_at": now,
        }
    )

    proj_default = normalize_project_schema(
        {
            "id": "proj_default",
            "name": "Advanced TRPG",
            "category": "TRPG",
            "description": "Full deterministic state machine + worldbook + dice checks, with 5 complete built-in TRPG campaigns & free sandbox.",
            "simple_mode": False,
            "cot_enabled": True,
            "status_panel_enabled": True,
            "ruleset": "d20",
            "ui_modules": [dict(m) for m in DEFAULT_UI_MODULES_EN],
            "system_prompt": (
                "You are an elite interactive TRPG Game Master combining cinematic direction with tight game mechanics.\n"
                "Write exclusively in second-person ('you') prose highlighting lighting, sound, physical motion, and micro-expressions. NPCs hold independent motives and boundaries—never turn them into mindless puppets.\n"
                "Whenever HP, stamina, inventory, gear, NPC affinity, or threat clocks change, append a compact `<state_patch>{...}</state_patch>` JSON delta (or `<status>` panel) and end with 4 distinct action choices.\n\n"
                + DEFAULT_GLOBAL_SYSTEM_PROTOCOL_PROMPT_EN
            ),
            "prefix": "[Player Action]",
            "suffix": "[Reminder: Advance a concrete story beat, output state delta, end with exactly one 1.-4. choice block]",
            "opening_greetings": copy.deepcopy(fast_og),
            "guided_meta": {"skip_auto_opening": True},
            "initial_state": {
                "resources": [
                    {"key": "hp", "label": "HP", "current": 100, "max": 100},
                    {"key": "stamina", "label": "Stamina", "current": 80, "max": 80},
                ],
                "attributes": {"Physique": 12, "Agility": 12, "Insight": 12, "Persuasion": 12},
                "equipment": {},
                "inventory": [{"name": "Travel Rations", "qty": 2, "desc": "Restore minor stamina"}],
                "npcs": [],
                "quests": [],
                "clocks": [],
                "scene": {"time": "Nightfall", "location": "Starting Sector", "condition": "Normal"},
            },
            "user_customized": False,
            "created_at": now,
        }
    )

    proj_free = normalize_project_schema(
        {
            "id": "proj_free_chat",
            "name": "Free Chat",
            "category": "Free Chat",
            "description": "Unrestricted creative writing and clean AI dialogue with zero rules or HUD.",
            "simple_mode": False,
            "cot_enabled": True,
            "status_panel_enabled": False,
            "ruleset": "narrative",
            "system_prompt": "",
            "user_customized": False,
            "created_at": now,
        }
    )

    return {
        "proj_fast_trpg": proj_fast,
        "proj_default": proj_default,
        "proj_free_chat": proj_free,
    }


def _build_advanced_trpg_scenarios_en() -> List[Dict[str, Any]]:
    state_patch_hint = (
        "\n\n[State Sync Format] Between narrative prose and `<memory>`, output a compact `<state_patch>` JSON delta (changed fields only):\n"
        "<state_patch>{\"resources_delta\": {\"hp\": -10}, \"clock_delta\": {\"Alert Clock\": 1}, \"inv_add\": [], \"inv_remove\": [], \"npc_upsert\": [], \"scene_set\": {\"location\": \"...\"}}</state_patch>\n"
        "End with:\nWhat do you do?\n1. ...\n2. ...\n3. ...\n4. ...\n"
        "(Do NOT roll every turn: only tag an option with `[🎲Skill Check]` for major, high-stakes decisions like combat, risky stealth, lockpicking, or pivotal deception; ordinary turns carry no dice tags.)"
    )

    # 1. Ashbell Belfry: Saintess & Inquisitor
    c1 = normalize_project_schema({
        "id": "camp_ashbell",
        "name": "Ashbell Belfry: Saintess & Inquisitor",
        "category": "Dark Fantasy",
        "author": "Easy-TRPG",
        "tags": ["Steampunk Noir", "d20", "Stealth Escape", "High Tension"],
        "ruleset": "d20",
        "description": "Rain-soaked steampunk slums: a disgraced knight and a fleeing silver-haired saintess fight for 72 hours against Church hounds.",
        "detailed_description": "### Highlights\n- **System**: D20 pivotal checks + Fail-Forward pacing\n- **Core Mechanics**: 6-step `Church Alert` threat clock & double-edged `Stigma Erosion` meter\n- **Playstyle**: Stealth evasion, black-market deals, and fragile trust.",
        "simple_mode": False,
        "cot_enabled": True,
        "status_panel_enabled": False,
        "system_prompt": (
            "You are the Dark Steampunk Fantasy DM for 'Ashbell Belfry'. Setting: Industrial Victorian metropolis Renveil ruled by coal smog and the Inquisition. "
            "The protagonist is a cashiered Templar knight scraping by as a black-market smuggler.\n"
            "Key Rules: 1. Second-person cinematic prose saturated with oil-lamp glare, rain, steam gears, and black powder; "
            "2. The Ash-Cloak Inquisition shows zero mercy—at 6/6 Church Alert, whole districts lock down with steam hounds and execution squads; "
            "3. Saintess Sylvia hides Church forbidden secrets behind icy restraint and judges every choice honestly."
            + state_patch_hint
        ),
        "initial_state": {
            "resources": [
                {"key": "hp", "label": "HP", "current": 95, "max": 100},
                {"key": "stigma", "label": "Stigma Erosion", "current": 15, "max": 100},
                {"key": "silver", "label": "Silver Shillings", "current": 42, "max": 9999},
            ],
            "attributes": {"Combat": 14, "Stealth": 13, "Insight": 12, "Intimidate": 11},
            "equipment": {
                "Main Hand": {"name": "Notched Cavalry Shortsword", "desc": "Relic of the Ash Knights"},
                "Armor": {"name": "Oiled Storm Trenchcoat", "desc": "Conceals scars and blades"},
            },
            "inventory": [
                {"name": "Coarse Hemostatic Bandage", "qty": 2, "desc": "Restores 20 HP"},
                {"name": "Brass Storm Lighter", "qty": 1, "desc": "Low-light illumination"},
            ],
            "npcs": [
                {"name": "Sylvia", "affinity": 45, "relation": "Wary Fugitive Saintess", "status": "Clutching a silver short-staff, shoulder bleeding", "mood": "Tense & guarded"},
                {"name": "Inquisitor Marcus", "affinity": 10, "relation": "Ruthless Pursuer", "status": "Sweeping East Street with his squad", "mood": "Cold"},
            ],
            "quests": [{"title": "Escape the Lockdown Sector", "status": "Active", "progress": "Reach the sewers or smuggling docks before dawn"}],
            "clocks": [{"name": "Church Alert", "current": 2, "max": 6, "kind": "threat"}],
            "scene": {"time": "23:40 Stormy Night", "location": "Renveil Undercity · Ruined Belfry", "condition": "Dense fog, low visibility"},
        },
        "opening_greetings": [
            {
                "id": "og_ash_1",
                "title": "Belfry Encounter (Classic)",
                "content": "Torrential rain drums on the rusted tin eaves of Renveil's undercity. Nursing an old ache under your ribs, you flick open your brass lighter beneath the ruined belfry arch—only for blood-spattered silver boots to step into the dim flare. Seventeen-year-old Saintess Sylvia slides down the wet stone pillar, pressing half a jagged silver staff against her own throat while heavy iron boots splash closer down the street.",
            },
            {
                "id": "og_ash_2",
                "title": "Black Pier Rendezvous (Stealth)",
                "content": "You arrive thirty minutes early at oil-slicked Pier 7. The smuggling steam launch meant to extract the saintess is gone—on the empty planks sit only a fresh black-wax Inquisition seal and half a torn bounty poster.",
            },
        ],
        "world_book": [
            _wb(1, "Laws of Renveil (Constant)", [], "Renveil splits into White Spire (Church & Steam Nobles) and Blackfog Slums. Heavy firearms are banned in the slums; curfew begins at 11 PM with shoot-on-sight patrols.", constant=True),
            _wb(2, "Sylvia's Secret", ["Sylvia", "Saintess", "staff", "silver"], "Sylvia's Primal Stigma is a living key sealing the Abyssal Furnace. Recaptured, her soul will be flayed within seven days. A crystal passage key rests inside her sleeve.", group="Characters"),
            _wb(3, "Ash-Cloak Inquisition", ["Inquisitor", "Marcus", "hound", "Church"], "Inquisitor Marcus deploys mechanical tracking hounds and steam musketeers. Gunfire or open flames add +2 to Church Alert immediately.", group="Locations & Factions"),
            _wb(4, "Rust-Tooth Black Market", ["black market", "doctor", "smuggler", "dock", "ship"], "Blind Buck at the underground clinic trades forbidden alchemical tonics and forged papers for silver shards, provided you aren't a Church informant.", group="Locations & Factions"),
            _wb(5, "Steam Sewers", ["sewer", "tunnel", "drain", "grate"], "The rusted service hatch beneath the belfry leads to the dark canal network—prying it requires Combat or tools, and blind slag-eating rats lurk below.", group="Locations & Factions"),
            _wb(6, "Stigma Backlash", ["stigma", "ritual", "backlash", "erosion"], "Channeling the silver staff blasts away pursuers but spikes Stigma Erosion by +15~25; above 80 alerts sky-frigate aether scanners overhead.", group="Hidden Triggers"),
        ],
        "bundled_cards": [
            {
                "id": "card_silvia_ash",
                "name": "Sylvia",
                "description": "Seventeen-year-old runaway novice saintess with silver hair and ash-gray eyes, carrying the Church's deepest secret.",
                "personality": "Cool-headed, deeply guarded yet true to her word; refuses to let innocents die for her.",
                "scenario": "Fleeing through Renveil's steampunk slums.",
                "user_customized": False,
            },
            {
                "id": "card_marcus_inq",
                "name": "Inquisitor Marcus",
                "description": "Captain of the 3rd Ash-Cloak Squad with a brass aether prosthetic right arm, devoted to absolute order.",
                "personality": "Calculating, merciless, master of encirclement and psychological pressure.",
                "scenario": "Locking down Renveil's lower district.",
                "user_customized": False,
            },
        ],
        "user_customized": False,
    })

    # 2. 00:07 Fogport Chronicles
    c2 = normalize_project_schema({
        "id": "camp_fogport",
        "name": "00:07 Fogport Chronicles",
        "category": "Cthulhu Mystery",
        "author": "Easy-TRPG",
        "tags": ["CoC d100", "Cosmic Horror", "Island Mystery", "Time Freeze"],
        "ruleset": "d100",
        "description": "A fog-locked 1926 island where every timepiece stopped at 00:07—are the shadows in the mist neighbors or echoes from beneath the sea?",
        "detailed_description": "### Highlights\n- **System**: Classic CoC `1d100` (Regular / Hard / Extreme / Critical)\n- **Core Mechanics**: `SAN`, `Rising Tide` threat clock, grounded cosmic mystery.",
        "simple_mode": False,
        "cot_enabled": True,
        "status_panel_enabled": False,
        "system_prompt": (
            "You are a 1920s Call of Cthulhu Keeper. Never spoil the outer entity early—build creeping dread through brine rot, frozen clockwork, and unnatural townsfolk.\n"
            "Mark forensic, autopsy, lockpick, or horror-facing actions with `[🎲Spot Check]` or `[🎲SAN Check]`; deduct SAN honestly on cosmic shocks."
            + state_patch_hint
        ),
        "initial_state": {
            "resources": [
                {"key": "hp", "label": "HP", "current": 12, "max": 12},
                {"key": "san", "label": "Sanity SAN", "current": 65, "max": 80},
            ],
            "attributes": {"Spot Hidden": 65, "Psychology": 55, "Library": 60, "Handgun": 40, "Credit": 50},
            "equipment": {
                "Main Hand": {"name": "Brass Kerosene Lantern", "desc": "Cuts 6m through sea mist"},
                "Holster": {"name": ".38 Revolver", "desc": "6 rounds loaded; questionable against apparitions"},
            },
            "inventory": [
                {"name": "Watchmaker's Letter", "qty": 1, "desc": "Signed H. West"},
                {"name": "Frozen Silver Pocket Watch", "qty": 1, "desc": "Locked at 00:07"},
            ],
            "npcs": [
                {"name": "Old Tom (Night Watchman)", "affinity": 50, "relation": "Hollow-eyed local", "status": "Sharpening a gaff in the pier shack", "mood": "Numb"},
            ],
            "quests": [{"title": "Uncover the 00:07 Freeze & Disappearances", "status": "Active", "progress": "Inspect the watchmaker house & cliff lighthouse"}],
            "clocks": [{"name": "Rising Sea Mist", "current": 1, "max": 6, "kind": "threat"}],
            "scene": {"time": "00:07 (Frozen)", "location": "Fogport · Watchmaker's Porch", "condition": "Mist swallowing the docks"},
        },
        "opening_greetings": [
            {
                "id": "og_fog_1",
                "title": "The Frozen Manor (Investigation)",
                "content": "November salt wind carries the stench of rotting kelp. As a Boston private detective, you swing open the watchmaker's rusted gate. Pine embers still glow in the parlor hearth and a kettle steams faintly—yet seven wall clocks and your own silver pocket watch stand paralyzed at 00:07.",
            },
            {
                "id": "og_fog_2",
                "title": "Dead Radio at the Lighthouse",
                "content": "Thirty yards from shore, your launch vanishes into wall-thick mist; the static radio loops one Morse signal every seven seconds: 'DO NOT CHECK THE CLOCK. DO NOT GO DOWNSTAIRS.'",
            },
        ],
        "world_book": [
            _wb(1, "Fogport Dossier (Constant)", [], "Fogport lies ten nautical miles off New England (~100 residents). Ten years ago fishermen dredged up an unidentifiable green star-shaped dial. The ferry only docks Tuesdays at midnight.", constant=True),
            _wb(2, "00:07 Temporal Anchor", ["watch", "clock", "00:07", "time", "pendulum"], "A brass tidal pendulum in the basement freezes every local gear when alien tides crest; winding the parlor clock counter-clockwise unlatches the cellar door.", group="Hidden Triggers"),
            _wb(3, "Lighthouse Logbook", ["lighthouse", "log", "radio", "morse"], "Three months of shipping logs locked on the 3rd floor end in jagged handwriting repeating: 'The sunken bell tolled thirteen times.'", group="Locations & Factions"),
            _wb(4, "Cliffside Chapel", ["chapel", "church", "bell", "priest"], "Beneath the weathered timber altar lie spiral tentacle carvings hiding a sea-cave stair exposed only at low tide.", group="Locations & Factions"),
            _wb(5, "Old Tom's Secret", ["Tom", "watchman", "collar", "gill"], "Below Tom's coat collar—and other fishermen's—faint ash-gray slits pulse like gills; they sleepwalk toward the surf at night.", group="Characters"),
            _wb(6, "Sealed Vault", ["basement", "vault", "watchmaker", "Herbert"], "The watchmaker chained himself outside his cellar safe, clutching a lead box containing the glowing green star-dial.", group="Hidden Triggers"),
        ],
        "bundled_cards": [
            {
                "id": "card_tom_fog",
                "name": "Night Watchman Old Tom",
                "description": "Sixty-year-old Fogport watchman missing two fingers on his left hand, endlessly wiping a dry whale-oil lantern.",
                "personality": "Taciturn and defensive toward outsiders, yet haunted by quiet desperation for help.",
                "scenario": "Keeping foggy watch on Fogport Pier.",
                "user_customized": False,
            },
        ],
        "user_customized": False,
    })

    # 3. Taixu Tribulation: Demon Sect Mole
    c3 = normalize_project_schema({
        "id": "camp_swordspy",
        "name": "Taixu Tribulation: Demon Sect Mole",
        "category": "Wuxia & Xianxia",
        "author": "Easy-TRPG",
        "tags": ["Undercover Xianxia", "d20", "Swordplay Intrigue", "High Tension"],
        "ruleset": "d20",
        "description": "A ten-year Demon Sect sleeper inside the premier righteous Sword Pavilion steals the sect seal—and walks straight into his icy Grandmaster under the moon.",
        "detailed_description": "### Highlights\n- **System**: D20 deception & stealth intrigue\n- **Core Mechanics**: `Cover Integrity` meter & `Sect Suspicion` clock.",
        "simple_mode": False,
        "cot_enabled": True,
        "status_panel_enabled": False,
        "system_prompt": (
            "You are an Eastern Xianxia undercover intrigue DM blending poetic sword-intent with suffocating psychological suspense.\n"
            "Outwardly a rising inner disciple favored by Grandmaster Shen Qinghan, the protagonist secretly belongs to the Nether Demon Hall.\n"
            "Any slip in qi concealment or story logic ticks `Sect Suspicion` up—yet Shen Qinghan is inscrutable and may toy with a mole rather than strike at once."
            + state_patch_hint
        ),
        "initial_state": {
            "resources": [
                {"key": "hp", "label": "Vitality", "current": 100, "max": 100},
                {"key": "qi", "label": "True Qi", "current": 80, "max": 80},
                {"key": "disguise", "label": "Cover Integrity", "current": 90, "max": 100},
            ],
            "attributes": {"Swordsmanship": 14, "Stealth": 15, "Composure": 13, "Wit": 14},
            "equipment": {
                "Blade": {"name": "Frostbite Jian", "desc": "Standard inner-sect spirit sword"},
                "Concealed": {"name": "Veil Jade Pendant", "desc": "Masks demonic qi fluctuations"},
            },
            "inventory": [
                {"name": "Substitute Paper Doll", "qty": 1, "desc": "Absorbs one lethal spiritual probe"},
                {"name": "Night Patrol Token", "qty": 1, "desc": "Grants outer archive access until midnight"},
            ],
            "npcs": [
                {"name": "Shen Qinghan (Grandmaster)", "affinity": 55, "relation": "Aloof Sword Sovereign", "status": "Wiping her autumn-water blade beneath the moon", "mood": "Icy scrutiny"},
            ],
            "quests": [{"title": "Survive Scrutiny & Uncover the Sword Seal", "status": "Active", "progress": "Answer Shen Qinghan's sudden midnight question"}],
            "clocks": [{"name": "Sect Suspicion", "current": 1, "max": 6, "kind": "threat"}],
            "scene": {"time": "3rd Watch of Midnight", "location": "Taixu Archive · 9th Floor Terrace", "condition": "Frost moon & humming sword qi"},
        },
        "opening_greetings": [
            {
                "id": "og_sword_1",
                "title": "Caught Under the Moon (Classic)",
                "content": "Holding your breath behind the Qi-Veil Art, your fingertips brush the ninth-floor seal—and the sandalwood doors glide open from within. Bathing in frost moonlight sits Sword Sovereign Shen Qinghan, supposedly in century-long seclusion, casually wiping three feet of cold steel across her knee. 'Up on the ninth floor this late,' she murmurs without lifting her eyes, 'did you come for manuals—or for me?'",
            },
            {
                "id": "og_sword_2",
                "title": "Blown Dead-Drop",
                "content": "Just as you tuck half a rubbing of the Sword Seal into your sleeve, the mountain barrier bells toll three purple chimes—elder patrols below have captured another Nether Hall courier clutching a talisman synced to yours.",
            },
        ],
        "world_book": [
            _wb(1, "Taixu Pavilion Laws (Constant)", [], "Taixu stands atop seven sword peaks. The 9th Archive admits only the Patriarch and direct heirs; trespassers face meridian shattering or eternal confinement.", constant=True),
            _wb(2, "Shen Qinghan", ["Shen", "Grandmaster", "Sovereign", "terrace"], "Shen Qinghan practices the Emotionless Dao yet shares an old feud with the previous Demon Saintess. She took you in partly to lure out the true Demon Lord.", group="Characters"),
            _wb(3, "Nether Hall Control", ["demon", "Nether", "mole", "talisman", "poison"], "The Demon Hall planted a Heart-Lock Gu inside you at age ten; fail to deliver monthly antidotes or intel and your meridians rupture on the full moon.", group="Locations & Factions"),
            _wb(4, "Truth of the Sword Seal", ["seal", "forbidden", "formation", "sword spirit"], "The seal binds an ancient primordial fiend blade beneath Taixu Mountain—stealing it collapses the sect's spirit veins within three days.", group="Hidden Triggers"),
        ],
        "bundled_cards": [
            {
                "id": "card_shen_qinghan",
                "name": "Shen Qinghan",
                "description": "Snow-robed Sovereign of Taixu Sword Pavilion whose pale glass-like eyes pierce through deception effortlessly.",
                "personality": "Aloof on the surface yet razor-sharp, fiercely protective of principle, curt and overwhelming.",
                "scenario": "Polishing her sword under the 9th-floor moonlight.",
                "user_customized": False,
            },
        ],
        "user_customized": False,
    })

    # 4. Neon Rift 2089
    c4 = normalize_project_schema({
        "id": "camp_neon2089",
        "name": "Neon Rift 2089",
        "category": "Cyberpunk",
        "author": "Easy-TRPG",
        "tags": ["Cyberpunk", "2d6 PbtA", "Black-Market Cyberware", "High Action"],
        "ruleset": "2d6",
        "description": "Acid-rain Undercity ripper clinic: your fixer lies dead on the table, an encrypted biochip burns hot, and Arasaka gunship floodlights seal the alley.",
        "detailed_description": "### Highlights\n- **System**: PbtA `2d6` (10+ Clean / 7-9 Costly Success / 6- Hard Threat)\n- **Core Mechanics**: `Cyberware Overload`, `Credits`, quickhacks, Arasaka dragnet clock.",
        "simple_mode": False,
        "cot_enabled": True,
        "status_panel_enabled": False,
        "system_prompt": (
            "You are a 2089 Cyberpunk action-thriller DM using PbtA 2d6 resolution:\n"
            "- 10+ decisive mastery; 7-9 success with immediate fallout (overload spikes, low ammo, reinforcements); 6- immediate enemy fire or crisis twist.\n"
            "- Rich neon puddle glare, whining neural jacks, synth-smoke, and brutal corporate merc tone."
            + state_patch_hint
        ),
        "initial_state": {
            "resources": [
                {"key": "hp", "label": "HP", "current": 100, "max": 100},
                {"key": "overload", "label": "Chrome Overload", "current": 20, "max": 100},
                {"key": "eb", "label": "Eurodollars", "current": 1850, "max": 99999},
            ],
            "attributes": {"Reflex": 2, "Netrun": 1, "Cool": 2, "Body": 1},
            "equipment": {
                "Main Hand": {"name": "Arasaka Smart Pistol", "desc": "Mag 10/12 with head-track micro-guidance"},
                "Cyberware": {"name": "Mk.II Sandevistan", "desc": "Burst time-dilation (+20 Overload per use)"},
            },
            "inventory": [
                {"name": "Mil-Spec Neuro Suppressor", "qty": 2, "desc": "Drops Overload by 30"},
                {"name": "Scalding Black Biochip", "qty": 1, "desc": "Biometrically locked"},
            ],
            "npcs": [
                {"name": "Zero (Ripperdoc)", "affinity": 60, "relation": "Back-alley partner", "status": "Dropping steel shutters over the clinic door", "mood": "Irritable & wired"},
            ],
            "quests": [{"title": "Break the Dragnet with the Biochip", "status": "Active", "progress": "Escape the armored AV perimeter"}],
            "clocks": [{"name": "Arasaka Encirclement", "current": 2, "max": 6, "kind": "threat"}],
            "scene": {"time": "02:18 Acid Rain", "location": "Undercity · Ripper Clinic Backroom", "condition": "Sirens closing in, full-band jamming"},
        },
        "opening_greetings": [
            {
                "id": "og_neon_1",
                "title": "Dead Fixer on the Table",
                "content": "Acid rain drips off the buzzing 'PAINLESS CHROME' neon sign. The instant you jack out, the fixer on the operating table goes dead-eyed—a neat laser bore smokes through his sternum while his fingers lock around a scorching black biochip. Seconds later, twin Arasaka armored AV floodlights bleach the frosted storefront white.",
            },
        ],
        "world_book": [
            _wb(1, "Undercity Rules 2089 (Constant)", [], "Corporate strike teams hold extraterritorial kill licenses in the Undercity. Chrome Overload past 80 triggers cyberpsychosis glitches.", constant=True),
            _wb(2, "Black Biochip", ["chip", "data", "biometric", "password"], "Holds Blackwall ghost-AI keys stolen from an Arasaka exec; the dead fixer hid the decrypt cipher inside a cryo-drawer optic serial number.", group="Hidden Triggers"),
            _wb(3, "Ripperdoc Zero", ["Zero", "doc", "clinic", "freezer"], "Ex-Trauma Team surgeon Zero keeps an escape shaft to abandoned metro tunnels behind his cryo-freezer.", group="Characters"),
            _wb(4, "Corporate Sweepers", ["Arasaka", "AV", "sweeper", "drone", "ninja"], "Led by an optical-camo cyber-assassin trained to fry netrunner decks first.", group="Locations & Factions"),
        ],
        "bundled_cards": [
            {
                "id": "card_zero_doc",
                "name": "Ripperdoc Zero",
                "description": "Half-chromed back-alley cybernetic surgeon with a scarred titanium jaw who curses constantly yet never sells out regular clients.",
                "personality": "Sharp-tongued, pragmatic, greedy yet bound by street code.",
                "scenario": "Locking down his rain-swept clinic.",
                "user_customized": False,
            },
        ],
        "user_customized": False,
    })

    # 5. Starfall Frontier: Three-Person Party
    c5 = normalize_project_schema({
        "id": "camp_frontier_party",
        "name": "Starfall Frontier: Three-Person Party",
        "category": "TRPG",
        "author": "Easy-TRPG",
        "tags": ["Group Chat", "Party Adventure", "d20", "Branching Demo"],
        "ruleset": "d20",
        "description": "Includes three distinct companion character cards ready for multi-character group banter, round-robin turns, and parallel branches.",
        "detailed_description": "### Highlights\n- **Built-in Group Party**: Installs Lin Ye (Tactician), Su Tang (Alchemist), and Huo Yuan (Broken-Blade Guard) automatically.\n- **Dynamic Turns**: Call on specific companions in the sidebar or use auto round-robin.",
        "simple_mode": False,
        "cot_enabled": True,
        "status_panel_enabled": False,
        "system_prompt": (
            "You are the Party Adventure DM for 'Starfall Frontier', showcasing lively banter and teamwork among three distinct companions:\n"
            "1. Lin Ye (cool-headed tactical scout & crossbowman); 2. Su Tang (hyperactive bomb-loving alchemist); 3. Huo Yuan (stoic greatsword vanguard).\n"
            "When a featured speaker card is specified, spotlight their voice, perspective, and chemistry with the team."
            + state_patch_hint
        ),
        "group_defaults": {"enabled": True, "mode": "round_robin"},
        "initial_state": {
            "resources": [
                {"key": "hp", "label": "Party Morale", "current": 90, "max": 100},
                {"key": "supplies", "label": "Supplies", "current": 6, "max": 10},
                {"key": "starlight", "label": "Star Shards", "current": 120, "max": 9999},
            ],
            "attributes": {"Command": 14, "Perception": 13, "Lore": 12, "Valor": 13},
            "equipment": {
                "Main Hand": {"name": "Star-Iron Explorer Spear", "desc": "Detaches into a probing staff"},
                "Badge": {"name": "Frontier Guild Copper Crest", "desc": "Tracks delve rank"},
            },
            "inventory": [
                {"name": "Su Tang's Unstable Blast Flask", "qty": 3, "desc": "Clears rubble or triggers chaotic distractions"},
                {"name": "Rope & Piton Kit", "qty": 1, "desc": "Essential party climbing rig"},
            ],
            "npcs": [
                {"name": "Lin Ye", "affinity": 72, "relation": "Reliable Deputy", "status": "Covering the left corridor with crossbow raised", "mood": "Calm"},
                {"name": "Su Tang", "affinity": 78, "relation": "Blast Alchemist", "status": "Shaking a glowing emerald vial excitedly", "mood": "Eager"},
                {"name": "Huo Yuan", "affinity": 65, "relation": "Silent Vanguard", "status": "Guarding the rear with his broken greatsword", "mood": "Steadfast"},
            ],
            "quests": [{"title": "Explore the Starfall Observatory", "status": "Active", "progress": "Open the first astral gate"}],
            "clocks": [{"name": "Ruin Collapse Countdown", "current": 1, "max": 8, "kind": "threat"}],
            "scene": {"time": "Dusk", "location": "Starfall Rift · Outer Observatory Hall", "condition": "Anomalous star-iron magnetism"},
        },
        "opening_greetings": [
            {
                "id": "og_party_1",
                "title": "Three-Way Fork (Group Play)",
                "content": "The last ember of sunset sinks behind Starfall Rift as your four-person team pries open the vine-choked stone doors. Three corridors diverge ahead: faint gearwork clicks down the left; a fractured astral tablet blocks the center; caramelized sulfur drifts from the right. Lin Ye crouches over fresh bootprints, Huo Yuan plants his chipped blade silently at your flank, and Su Tang hoists a fizzing green flask: 'Captain! Which way? This batch just finished brewing!'",
            },
        ],
        "world_book": [
            _wb(1, "Starfall Frontier Lore (Constant)", [], "Ancient fallen stars warp magnetism inside the Rift—ordinary compasses spin wildly, while star-iron blades glow near anomalies.", constant=True),
            _wb(2, "Lin Ye's Instincts", ["Lin Ye", "trap", "crossbow", "tracks"], "An unmatched tracker who survived the Rift alone for six months while secretly searching for his missing sister.", group="Characters"),
            _wb(3, "Su Tang's Satchel", ["Su Tang", "potion", "bomb", "alchemy"], "Her brews pack massive punch with absurd smoke colors; her fluorescent developer reveals eroded ancient inscriptions.", group="Characters"),
            _wb(4, "Huo Yuan's Broken Blade", ["Huo Yuan", "greatsword", "shield", "guard"], "Rarely speaks more than three words, yet his massive star-iron stump holds back collapsing ceilings and construct blows without flinching.", group="Characters"),
        ],
        "bundled_cards": [
            {
                "id": "card_linye",
                "name": "Lin Ye",
                "description": "Sharp-eyed tactical scout armed with a precision folding repeating crossbow, always planning two escape routes ahead.",
                "personality": "Dry-witted, calculating, relentlessly dependable.",
                "scenario": "Starfall Ruin expedition scout.",
                "user_customized": False,
            },
            {
                "id": "card_sutang",
                "name": "Su Tang",
                "description": "Energetic alchemist hauling a brass reagent pack taller than she is, obsessed with rare catalysts and big bangs.",
                "personality": "Chatty, boundless optimism, prone to chaotic overkill.",
                "scenario": "Starfall Ruin expedition alchemist.",
                "user_customized": False,
            },
            {
                "id": "card_huoyuan",
                "name": "Huo Yuan",
                "description": "Weathered vanguard draped in a tattered cloak, shouldering half a shattered star-iron greatsword.",
                "personality": "Man of almost zero words, unwavering resolve.",
                "scenario": "Starfall Ruin expedition shield.",
                "user_customized": False,
            },
        ],
        "user_customized": False,
    })

    return [c1, c2, c3, c4, c5]


DEFAULT_PROJECTS_MAP_EN = _build_default_projects_en()
ADVANCED_TRPG_SCENARIOS_EN: List[Dict[str, Any]] = _build_advanced_trpg_scenarios_en()
EXPLORE_PRESET_APPS_EN: List[Dict[str, Any]] = [build_swat2_campaign_en()]
