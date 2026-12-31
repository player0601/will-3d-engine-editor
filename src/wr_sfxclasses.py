
SFX_CLASSES = {

    "sfx_flame": {
        "cls": "wrsfxFLAME",
        "src": "sfx_flame.cpp @ 322136",
        "what": "A torch or brazier flame: a 4x8 flipbook on the FLAME node, "
                "optional spark and smoke emitters, and an optional dynamic "
                "light. A random-phase controller flips it between burning "
                "and out.",
        "nodes": [
            ("FLAME", "prefix", True,
             "objFindNameN(root, \"FLAME\", 5) is the first thing "
             "wrsfxFLAME::ProcessMsg does on init, and it returns "
             "immediately if the node is not there -- no flame, no light, "
             "no emitters, and nothing in the log"),
        ],
        "keys": [
            ("FLAME", "isDayNight", "int", "absent = off",
             "the master switch for the spark and smoke emitters. Read with "
             "GetInt, which is sscanf(\"%d\") and nothing else, so "
             "isDayNight = Yes reads as ABSENT and the flame stays bare"),
            ("FLAME", "size", "float", "1.0",
             "scales the instance and the light radius. Read INSIDE the "
             "isDayNight branch, so without isDayNight it is never looked at "
             "-- 91 flames across the shipped levels set it anyway"),
            ("FLAME", "isStartSFX", "bool", "on",
             "whether the flame starts lit. GetBool, so yes/no both work -- "
             "but it too is only read when isDayNight is on"),
            ("FLAME", "isLight", "int", "absent = off",
             "creates the pteSPOT_ANIM dynamic light. GetInt again -- "
             "isLight = Yes does not turn it on"),
            ("FLAME", "lightDistOff", "float", "20.0",
             "distance past which the light stops being submitted"),
            ("FLAME", "exclude1..exclude9", "str", "-",
             "scene object names passed to pteSPOT::AddObjExclude, so the "
             "light does not spill onto them. Built with "
             "sprintf(\"exclude%d\"), numbered 1 to 9"),
        ],
        "seqs": ["0 UNUSED (the unlit pose)", "1 STAY", "2 START", "3 STOP"],
        "actions": ["START", "STOP"],
        "notes": [
            "_entAnimSetSeqName strips everything up to \"_SEQ_\", so the "
            "names the template needs are UNUSED / STAY / START / STOP. "
            "sfx_flame.tpl ships STAY, START and STOP; slot 0 is left empty "
            "and is what the flame shows when isDayNight is off.",
            "It records the day/night broadcasts 0x4ce and 0x4cf into two "
            "flag bits that nothing in the class ever reads. Whatever "
            "isDayNight once meant, it is now just an on switch.",
            "isDayNight gates everything: GetInt returns 0 for a missing "
            "key, and the whole remainder of init -- size, isStartSFX, the "
            "spark and smoke emitters -- sits in the else branch. Without "
            "it the flame is put on sequence slot 0 and that is all.",
        ],
    },

    "sfx_dust": {
        "cls": "wrsfxDUST",
        "src": "sfx_dust.cpp @ 321809",
        "what": "The dust a running centaur kicks up. One emitter, tinted "
                "every frame from gsEffEnvirColor under its owner, its rate "
                "scaled from 0 to 30/s by the OWNER'S SPEED (1 to 5 u/s) -- "
                "not by the camera. Created only by aiCENT::ProcessINIT.",
        "nodes": [
            ("DUST", "exact", True,
             "objFindName(root, \"DUST\"); without it ProcessMsg returns "
             "before the emitter is ever built"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [
            "No script keys at all. Its two distance thresholds, its Y "
            "scale and its emitter size come from the create-data block, "
            "which only C++ can fill -- so a hand-placed sfx_dust gets "
            "whatever was left in that memory.",
            "It follows its owner: message 3 (owner died) makes it post "
            "its own destroy.",
        ],
    },

    "sfx_portal": {
        "cls": "wrsfxPORTAL",
        "src": "sfx_portal.cpp @ 330690",
        "what": "A portal: flame and spark emitters on one node, an "
                "environment-map shader on another, and a looping sound.",
        "nodes": [
            ("emitter", "exact", True,
             "objFindName(root, \"emitter\") -- the flame and spark "
             "emitters are bound to it and the class gives up without it"),
            ("&ds_view", "exact", False,
             "the surface the environment map is projected onto. Missing, "
             "the shader keeps an identity matrix and the portal renders "
             "with the wrong projection instead of not at all"),
        ],
        "keys": [
            ("PORTAL", "tex", "str", "-",
             "texture for the environment-map shader. Without it no shader "
             "is created -- the emitters still run, so you get sparks "
             "around an empty frame"),
            ("PORTAL", "isStartSFX", "bool", "on",
             "whether the portal starts open"),
        ],
        "seqs": [],
        "actions": ["START", "STOP"],
        "notes": [
            "wrsfxPORTAL::Enable sets its own enabled bit with |= 1 on BOTH "
            "branches and never clears it. So the first START works, STOP "
            "works, and every START after that falls through to the stop "
            "branch and closes the portal again. A portal can be opened "
            "once. This is an engine bug, not something the level can fix.",
        ],
    },

    "sfx_water_stream": {
        "cls": "wrsfxWATER",
        "src": "sfx_water.cpp @ 334881",
        "what": "A jet of water with impact spray. The instance is turned to "
                "face where the jet predicts it will land.",
        "nodes": [
            ("emitter", "exact", True,
             "objFindName(root, \"emitter\"); all three emitters hang off "
             "it"),
        ],
        "keys": [
            ("WATER", "height", "float", "1.0",
             "how far BELOW the emitter the collision plane sits -- where "
             "the particles die and the spray appears"),
            ("WATER", "size", "float", "1.0",
             "scales all three emitters"),
        ],
        "seqs": [],
        "actions": [],
        "notes": [
            "The section is [WATER]. sfx_water_stream.tpl ships a [STREAM] "
            "section with a height in it, and the string \"STREAM\" does "
            "not appear anywhere in the engine -- that section is dead "
            "data that has never been read. Put height under [WATER].",
            "No action handling: a stream runs from level load and cannot "
            "be turned off from script.",
        ],
    },

    "sfx_water_splash": {
        "cls": "pwpWSFX_SPLASH",
        "src": "pwp_water_sfx.cpp @ 312183",
        "what": "The splash when something enters water. Particles plus "
                "expanding ripples.",
        "nodes": [
            ("emitter", "exact", True, "the area both emitters use"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [
            "One-shot, and violently so: it posts its own destroy message "
            "in the same frame it starts emitting. The detached emitters "
            "outlive it. Placing one by hand in a level gets you a single "
            "splash at load and nothing after.",
        ],
    },

    "sfx_water_expl": {
        "cls": "pwpWSFX_EXPL",
        "src": "pwp_water_sfx.cpp @ 312187",
        "what": "An underwater explosion: two particle bursts and ripples at "
                "twice splash scale.",
        "nodes": [
            ("emitter", "exact", True, "the area all three emitters use"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": ["One-shot, same self-destroying pattern as "
                  "sfx_water_splash."],
    },

    "lava": {
        "cls": "wrsfxLAVA",
        "src": "sfx_lava.cpp @ 325238",
        "what": "The lava surface itself. Every `time` seconds it launches "
                "blobs from random points on an emitter mesh.",
        "nodes": [],
        "keys": [
            ("LAVA", "nameEmitter", "str", "first faced object",
             "a SCENE object name -- the mesh whose face centres the blobs "
             "launch from. Resolved against the level's root, not the "
             "template"),
            ("LAVA", "countSrcPoly", "int", "100",
             "how many random face centres to sample as launch points"),
            ("LAVA", "time", "float", "-",
             "seconds between launches"),
            ("LAVA", "count", "int", "2", "blobs per launch"),
            ("LAVA", "countDisp", "int", "1",
             "random spread around count: you get count +/- countDisp"),
            ("LAVA", "speedXZ", "float", "-", "horizontal launch speed"),
            ("LAVA", "speedY", "float", "-", "vertical launch speed"),
            ("LAVA", "speedYDisp", "float", "-",
             "random spread on the vertical speed"),
        ],
        "seqs": [],
        "actions": [],
        "notes": [
            "These are read off the TEMPLATE's property sheet, not the "
            "instance's -- and animINST::GetBool-style whole-sheet "
            "substitution means an instance sheet does not merge with it, "
            "it replaces it.",
            "Launching is server-side only, so in multiplayer the blobs "
            "come from the host.",
            "Each launch spawns one sfx_lava_start at the source and one "
            "sfx_lava_pjl above it.",
            "The class string \"lava\" is registered twice -- waterLAVA in "
            "the engine and wrsfxLAVA in the game. The game's registration "
            "runs later and overwrites the slot, so wrsfxLAVA is what you "
            "get.",
        ],
    },

    "sfx_lava_start": {
        "cls": "wrsfxLAVA_START",
        "src": "sfx_lava.cpp @ 325226",
        "what": "The burst at the surface where a lava blob launches.",
        "nodes": [
            ("emitter", "prefix", True,
             "objFindNameN, so emitter_&nc_&h in the shipped template is "
             "fine"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": ["Self-destructs after 1.5 seconds."],
    },

    "sfx_lava_pjl": {
        "cls": "wrsfxLAVA_PJL",
        "src": "sfx_lava.cpp @ 325230",
        "what": "The flying lava blob. A projectile with a burning trail "
                "that spawns sfx_lava_expl where it lands.",
        "nodes": [],
        "keys": [],
        "seqs": ["0 played on launch"],
        "actions": [],
        "notes": [
            "No node lookup -- the template's mesh is just what you see.",
            "Damage comes from the projectile base class, not from any "
            "script key.",
        ],
    },

    "sfx_lava_expl": {
        "cls": "wrsfxLAVA_EXPL",
        "src": "sfx_lava.cpp @ 325234",
        "what": "Where a lava blob lands: a glow, a burn plume and sparks.",
        "nodes": [
            ("&burn_emitter", "prefix", True, "the burn plume's area"),
            ("&sparks_emitter", "prefix", True, "the sparks' area"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": ["Self-destructs on a short timer."],
    },

    "sfx_altar": {
        "cls": "wrsfxALTAR",
        "src": "sfx_altar.cpp @ 312788",
        "what": "The altar an enemy is summoned from: lightning emitters, a "
                "looping animation and a looping sound.",
        "nodes": [
            ("emitter_bottom", "exact", True,
             "the lower lightning always needs it"),
            ("emitter_top", "exact", False,
             "the upper lightning. REQUIRED unless isNoTop is yes -- with "
             "isNoTop off and this node missing, init returns early and "
             "the altar is inert"),
            ("top_dummy", "exact", False,
             "used instead of emitter_top when isNoTop is yes"),
        ],
        "keys": [
            ("ALTAR", "isNoTop", "bool", "no",
             "no (or absent) means two lightning emitters and emitter_top "
             "is required; yes means one, and top_dummy is used instead"),
            ("ALTAR", "isStartSFX", "bool", "on",
             "whether the altar starts running"),
        ],
        "seqs": ["0 looped while the altar is on"],
        "actions": ["START", "STOP"],
        "notes": [
            "STOP hides the instance outright, it does not just stop the "
            "particles.",
        ],
    },

    "sfx_altar_fireball": {
        "cls": "wrsfxALTAR_FIREBALL",
        "src": "sfx_altar.cpp @ 312779",
        "what": "The fireball thrown from an altar to where an enemy will "
                "appear. On impact it bursts and unhides the enemy.",
        "nodes": [
            ("&h_&nc_area", "exact", True, "the trail emitter's area"),
            ("&h_&nc_area_explos", "exact", False,
             "the burst area. Missing, the fireball still flies and lands, "
             "it just arrives without the puff"),
        ],
        "keys": [
            ("ALTAR", "sourceName", "str", "-",
             "an INSTANCE name -- usually the sfx_altar the fireball is "
             "thrown from. Read off the NPC's sheet, not the altar's"),
            ("ALTAR", "sourceHeight", "float", "0.0",
             "added to that instance's Y, so the fireball leaves the top of "
             "the altar rather than its base"),
        ],
        "seqs": [],
        "actions": [],
        "notes": [
            "If sourceName is missing or names an instance that is not in "
            "the level, the fallback is the WORLD ORIGIN at y = 5. The "
            "fireball flies in from the corner of the map. That is the "
            "usual cause of \"the enemy spawns but the effect comes from "
            "nowhere\".",
            "The chain starts on the NPC, not on the altar: the enemy's "
            "template needs [AI_PROP] isAltarOpp = yes. That hides the NPC "
            "and posts the message that throws the fireball; the impact "
            "unhides it.",
        ],
    },

    "sfx_trading_altar": {
        "cls": "wrsfxTRADING_ALTAR",
        "src": "sfx_trading_altar.cpp @ 334131",
        "what": "The five-second power-up effect that plays over a "
                "multiplayer trading altar once someone buys from it.",
        "nodes": [
            ("source_glow", "exact", True, "the glow's emission area"),
            ("plane01", "prefix", True, "first trail plane"),
            ("plane02", "prefix", True, "second trail plane"),
            ("plane03", "prefix", True,
             "third trail plane. The loop is fixed at three -- a fourth is "
             "never looked for, and any one missing stops init"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [
            "Lives exactly 5 seconds and then destroys itself.",
            "You do not place this: wrsobTRA_ALTAR spawns it when a button "
            "is pushed. Which power-up it shows, and its scale, come from "
            "the create-data.",
        ],
    },

    "sob_tra_altar": {
        "cls": "wrsobTRA_ALTAR",
        "src": "sob_trading_altar.cpp @ 338285",
        "what": "The multiplayer trading altar. A button binds itself to the "
                "nearest one; pushing it makes the altar play its animation, "
                "spawn sfx_trading_altar, and then grant the power-up.",
        "nodes": [
            ("place_effect", "prefix", True,
             "where sfx_trading_altar is spawned"),
            ("emitter", "prefix", True, "the ambient emitter's area"),
        ],
        "keys": [],
        "seqs": ["0 the altar's own animation, its length sets the delay"],
        "actions": [],
        "notes": [
            "The power-up is granted by a network notify sent after the "
            "effect, so a single-player level gets the animation and the "
            "particles and no power-up.",
        ],
    },

    "sob_tra_button": {
        "cls": "wrsobTRA_BUTTON",
        "src": "sob_trading_altar.cpp @ 338289",
        "what": "The button a player stands on to buy a power-up. Binds "
                "itself to the nearest sob_tra_altar instance at load.",
        "nodes": [
            ("player_pos", "prefix", True,
             "where the player is placed while buying"),
        ],
        "keys": [
            ("TRA_BUTTON", "nameEffect", "str", "-",
             "which power-up. Compared with stricmp against exactly three "
             "strings: quad_damage, unholy_armor, slow_motion. Anything "
             "else and the button does nothing"),
        ],
        "seqs": [],
        "actions": [],
        "notes": [
            "No sob_tra_altar in the level means no binding, and the "
            "button is dead.",
            "The player has to be within 2 units and inside a 90-degree "
            "cone of the button face.",
        ],
    },

    "sob_tra_camera": {
        "cls": "wrsobTRA_CAMERA",
        "src": "sob_trading_altar.cpp @ 338293",
        "what": "The camera move that plays over a power-up purchase. One "
                "dummy per power-up type.",
        "nodes": [
            ("camera_qd", "exact", True, "quad damage"),
            ("camera_ua", "exact", True, "unholy armor"),
            ("camera_sm", "exact", True, "slow motion"),
        ],
        "keys": [],
        "seqs": ["0 the camera path"],
        "actions": [],
        "notes": [
            "All three are required even in a level that only sells one "
            "power-up: the loop walks a fixed table and gives up on the "
            "first miss.",
            "It is spawned with class sob_tra_camera and template "
            "sfx_trading_altar_camera -- the names do not match, which is "
            "why searching the levels for the class finds nothing.",
        ],
    },

    "sob_geyser": {
        "cls": "wrsobGEYSER",
        "src": "sob_geyser.cpp @ 336536",
        "what": "A geyser that idles with a smoke plume and erupts on a "
                "random interval.",
        "nodes": [
            ("&effect_root", "prefix", True,
             "only its SCALE is read, and that scale sizes all three "
             "emitters -- but it is looked up first, so without it the "
             "geyser never starts"),
            ("&idle_smoke_emitter", "prefix", True, "the idle plume"),
            ("&expl_smoke_emitter", "prefix", True, "the eruption plume"),
            ("&expl_glow_emitter", "prefix", True, "the eruption glow"),
        ],
        "keys": [],
        "seqs": ["0 idle", "1 eruption"],
        "actions": [],
        "notes": [
            "Erupts for a fixed 0.667 seconds, then idles for a random "
            "interval. It runs itself from load and cannot be triggered.",
            "It does no damage of its own.",
        ],
    },

    "sfx_fountain": {
        "cls": "wrsfxFOUNTAIN",
        "src": "sfx_fountain.cpp @ 322985",
        "what": "A fountain: three stacked water emitters plus falling drops.",
        "nodes": [
            ("&h_&nc_AreaTop", "exact", True, "top jet"),
            ("&h_&nc_AreaMed", "exact", True, "middle"),
            ("&h_&nc_AreaBot", "exact", True, "base"),
            ("&h_&nc_AreaDrops", "exact", True, "the falling drops"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": ["Ambient: starts at load, no way to stop it."],
    },

    "sfx_waterfall": {
        "cls": "wrsfxWATERFALL",
        "src": "sfx_wfall.cpp @ 335302",
        "what": "A waterfall: foam rising where the water lands. The falling "
                "water itself is ordinary sheets in the template whose names "
                "carry &atv_, which scrolls their texture.",
        "nodes": [
            ("&h_&nc_area", "prefix", True,
             "where foam rises: one emitter per node, at most 9. Without any "
             "there is no foam, but the sheets still move"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [
            "The speed of the water is in the node name: &atv_-0.303 moves the "
            "texture -0.303 of its height every second. lev_3_1, lev_7_3 and "
            "lev_9_4 all work this way. It runs from level load and has no "
            "command to stop it.",
        ],
    },

    "sfx_mirrors": {
        "cls": "wrsfxMIRRORS",
        "src": "sfx_mirrors.cpp @ 328648",
        "what": "The mirror puzzle's light beam in lev_5_3: a beam from a "
                "mask to a mirror with a growing glow at both ends. It is "
                "invisible until it gets UNLOCK; then it appears, plays its "
                "first sequence once and the two glows start.",
        "nodes": [
            ("&mask_emitter", "prefix", True,
             "where the beam starts: the bigger glow (grows to about 9.5 "
             "units). Without it the entity gives up and nothing glows"),
            ("&mirror_emitter", "prefix", True,
             "where the beam ends: the smaller glow (grows to about 6.3 "
             "units). Also required"),
        ],
        "keys": [
            ("IACTIVE", "nmbLocks", "int", "0",
             "lev_5_3 uses 1. It is what makes [ON_UNLOCK] run when the "
             "UNLOCK arrives"),
            ("SOUND", "name", "str", "-",
             "lev_5_3 plays sfx_mirror_puzzle with action = \"UNLOCK\" and "
             "[SOUND_CHN] minDist = 90, maxDist = 180"),
        ],
        "seqs": ["0 played once on UNLOCK (the beam's scrolling textures)"],
        "actions": ["UNLOCK"],
        "notes": [
            "UNLOCK is the only command. The early build also had LOCK "
            "(hide it again); patch 1.2 removed that, so once it is lit it "
            "stays lit.",
            "The textures: sfx_mirror_beam for the beam, sfx_mirror_glow "
            "for the disc, sfx_mirror_part for the two glows (that one is "
            "built into the game). The beam parts are named "
            "&ds_&ln_&lt_&tra_255: both sides, unlit, added on top of the "
            "picture.",
            "How lev_5_3 chains it: the first treasure's [ON_COMPLETE] "
            "sends UNLOCK to Actor_cinematic. The cinematic's [ON_UNLOCK] "
            "sends UNLOCK to Actor_mirror_sfx_1 after 0.5 s, so the "
            "camera sees it light up. Its own [ON_UNLOCK] sends START "
            "with s1_name = \"HIDE\" to Actor_MIRR1 (a dynamic), which "
            "takes the cover off the mirror. Treasures 2 to 4 do the same "
            "for mirrors 2 to 4, without a cinematic.",
            "To use it in another level: Add > Export actor to library in "
            "lev_5_3 for Actor_mirror_sfx_1, then import it and send it "
            "UNLOCK from anything (a pickup, a trigger, a button). Turn on "
            "View > Effect particles to see the glows here.",
        ],
    },

    "sfx_treasure": {
        "cls": "wrsfxTREASURE",
        "src": "sfx_treasure.cpp @ 334590",
        "what": "Sparkles over a treasure pickup, auto-scaled to whatever it "
                "is attached to.",
        "nodes": [("emitter", "exact", True, "the sparkle area")],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [],
    },

    "sfx_item": {
        "cls": "wrsfxITEM",
        "src": "sfx_item.cpp @ 325004",
        "what": "A pickup glow that the shipped pickups never use: "
                "wrITEM::CreateSfx @0049BB10 builds its own wrITEM_SPARKS "
                "emitter when [ITEM] sfxName is the default \"sfx_item\", "
                "and only creates an entity for any other name. Two "
                "emission areas, re-bound every frame.",
        "nodes": [
            ("emitter_1", "exact", True, "first area"),
            ("emitter_2", "exact", True, "second area"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": ["Scaled from the item's bounding sphere, never below 0.2."],
    },

    "sfx_bridge": {
        "cls": "wrsfxBRIDGE",
        "src": "sfx_bridge.cpp @ 317643",
        "what": "A bridge that shudders: alternates two animations on a 2 to "
                "10 second timer and drives sfx_bridge_crash in step.",
        "nodes": [],
        "keys": [],
        "seqs": ["0 and 1, alternating"],
        "actions": [],
        "notes": ["It spawns its own sfx_bridge_crash at init."],
    },

    "sfx_bridge_crash": {
        "cls": "wrsfxBRIDGE_CRASH",
        "src": "sfx_bridge.cpp @ 317651",
        "what": "Dust falling from a shuddering bridge, seven plumes in two "
                "groups.",
        "nodes": [("&h_&nc_plane%d" % i, "exact", True,
                   "dust plume %d of 7 -- each is a separate lookup" % i)
                  for i in range(1, 8)],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [],
    },

    "sob_niche": {
        "cls": "wrsobNICHE",
        "src": "sob_niche.cpp @ 337183",
        "what": "A wall niche that shatters into rigid fragments.",
        "nodes": [],
        "keys": [
            ("NICHE", "nPiece", "int", "-", "how many fragments"),
            ("NICHE", "tex", "str", "-", "texture for the fragments"),
            ("NICHE", "distFromEdge", "float", "1.2 or 0.05",
             "how far in from the edge the break line runs. The default "
             "depends on how the instance is tilted"),
        ],
        "seqs": [],
        "actions": [],
        "notes": ["Spawns sfx_niche_explode and nch_rigid fragments."],
    },

    "sfx_niche_explode": {
        "cls": "wrsfxNICHE_EXPLODE",
        "src": "sfx_niche.cpp @ 328924",
        "what": "The grit and dust when a niche shatters.",
        "nodes": [
            ("&h_&nc_areaGrit1", "exact", True, "first grit burst"),
            ("&h_&nc_areaGrit2", "exact", True, "second grit burst"),
            ("&h_&nc_areaDust", "exact", True, "the dust"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [],
    },

    "sob_blade": {
        "cls": "wrsobBLADE",
        "src": "sob_blade.cpp @ 335937",
        "what": "A swinging blade trap. Kills whatever is inside its kill "
                "area within the range band.",
        "nodes": [],
        "keys": [
            ("SOB_BLADE", "trackObj", "str", "-",
             "the node the blade tracks. NAMED BY THIS KEY, so the node "
             "name is whatever you put here"),
            ("SOB_BLADE", "killArea", "str", "-",
             "the node whose volume kills"),
            ("SOB_BLADE", "killRangeMin", "float", "-",
             "near edge of the lethal band"),
            ("SOB_BLADE", "killRangeMax", "float", "-", "far edge"),
            ("SOB_BLADE", "isForwAxisX", "bool", "-", "swing axis"),
            ("SOB_BLADE", "isUseAxisX", "bool", "-", "swing axis"),
            ("SOB_BLADE", "isForwAxisY", "bool", "-", "swing axis"),
            ("SOB_BLADE", "isUseAxisY", "bool", "-", "swing axis"),
        ],
        "seqs": [],
        "actions": [],
        "notes": [
            "One of only two classes that LOGS a missing node "
            "(\"SOB_BLADE: Cannot find object %s\"), so this one you can "
            "actually debug from the game.",
        ],
    },

    "sob_spike": {
        "cls": "wrsobSPIKE",
        "src": "sob_spikes.cpp @ 338109",
        "what": "A spike trap.",
        "nodes": [("&spike", "prefix", True, "the spike geometry")],
        "keys": [
            ("SOB_SPIKE", "killRange", "float", "-", "lethal distance"),
            ("SOB_SPIKE", "isForwAxisX", "bool", "-", "which way it drives"),
            ("SOB_SPIKE", "isForwAxisY", "bool", "-", "which way it drives"),
        ],
        "seqs": [],
        "actions": [],
        "notes": ["Logs a missing node, like sob_blade."],
    },

    "sob_katapult": {
        "cls": "wrsobKATAPULT",
        "src": "sob_katapult.cpp @ 337057",
        "what": "A launcher that throws the player to a named instance.",
        "nodes": [("chasha", "prefix", True, "the cup the player stands in")],
        "keys": [
            ("KATAPULT", "target", "str", "-",
             "an INSTANCE name -- where the player is thrown. Missing, the "
             "stored target keeps whatever it was and the throw goes "
             "somewhere arbitrary"),
            ("KATAPULT", "height", "float", "-",
             "apex of the arc, which decides how long the flight lasts"),
        ],
        "seqs": [],
        "actions": [],
        "notes": [],
    },

    "sob_tree": {
        "cls": "wrsobTREE",
        "src": "sob_tree.cpp @ 339359",
        "what": "Turns a tree's leaf geometry into billboards at load.",
        "nodes": [
            ("leaves_root", "prefix", True,
             "the subtree that gets converted"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [
            "A leaf node whose name contains &v becomes a vertical-axis "
            "billboard instead of a full one.",
        ],
    },

    "sfx_perseus": {
        "cls": "wrsfxPERSEUS",
        "src": "sfx_perseus.cpp @ 329765",
        "what": "The Perseus lightning beam: two animated lightning planes, "
                "sparks, and a length control.",
        "nodes": [
            ("end_effect", "exact", True, "far end of the beam"),
            ("length_control", "exact", True, "how long the beam is"),
            ("emitter", "exact", True, "the sparks"),
            ("lightning_1_&ds", "exact", True, "first lightning plane"),
            ("lightning_2_&ds", "exact", True, "second lightning plane"),
        ],
        "keys": [],
        "seqs": ["0 played on init"],
        "actions": [],
        "notes": ["Both lightning planes carry a 4x1 flipbook."],
    },

    "sfx_zeus_lgtn": {
        "cls": "wrsfxZEUS_LGTN",
        "src": "sfx_zeus.cpp @ 335551",
        "what": "Zeus's lightning: a glow and a particle burst.",
        "nodes": [
            ("&glow_emitter", "prefix", True, "the glow"),
            ("&parts_emitter", "prefix", True, "the particles"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [],
    },

    "sfx_appear": {
        "cls": "wrsfxAPPEAR",
        "src": "sfx_appear.cpp @ 314104",
        "what": "The burst an enemy materialises out of, plus a scorch mark "
                "on the floor.",
        "nodes": [("emitter", "exact", True, "the burst area")],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [
            "One-shot: it finds the floor, drops a scorch mark, plays a "
            "sound and destroys itself.",
            "It refuses to spawn within 6 units of another one, so two "
            "enemies appearing together share a single burst.",
        ],
    },

    "sfx_opp_appear": {
        "cls": "wrsfxOPP_APPEAR",
        "src": "sfx_opp_appear.cpp @ 329468",
        "what": "The multiplayer opponent spawn burst.",
        "nodes": [("emitter", "exact", True, "the burst area")],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [],
    },

    "sfx_barrel_expl": {
        "cls": "wrsfxBARREL_EXPLODE",
        "src": "sfx_barrel.cpp @ 315509",
        "what": "An exploding barrel: fire, glow and fragments.",
        "nodes": [("center", "exact", True, "the burst origin")],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [],
    },

    "vase_destroy": {
        "cls": "wrsfxDESTROY_VASE",
        "src": "sfx_destroy.cpp @ 320542",
        "what": "A breakable vase.",
        "nodes": [
            ("geom_debris", "exact", True,
             "the shards the vase breaks into"),
        ],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [],
    },

    "tripod": {
        "cls": "wrsfxDESTROY_TRIPOD",
        "src": "sfx_destroy.cpp @ 320546",
        "what": "A breakable tripod brazier.",
        "nodes": [("geom_debris", "exact", True, "the shards")],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [
            "Its flame is a real sfx_flame entity the class creates for "
            "itself, off nodes flame_source and flame_emitter.",
        ],
    },

    "mirror": {
        "cls": "wrsfxDESTROY_MIRROR",
        "src": "sfx_destroy.cpp @ 320550",
        "what": "A breakable mirror.",
        "nodes": [("geom_debris", "exact", True, "the shards")],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [],
    },

    "barrel": {
        "cls": "wrsfxDESTROY_BARREL",
        "src": "sfx_destroy.cpp @ 320554",
        "what": "A breakable barrel that damages what is near it when it "
                "goes.",
        "nodes": [("geom_debris", "exact", True, "the shards")],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [],
    },

    "flare": {
        "cls": "wrsfxFLARE",
        "src": "sfx_flare.cpp @ 322848",
        "what": "A lens flare.",
        "nodes": [],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [
            "Registered twice, engine then game -- the game's wrsfxFLARE "
            "overwrites flrFLARE.",
        ],
    },

    "wr_ui_cherep": {
        "cls": "wrUI_SKULL",
        "src": "wr_ui.cpp @ 347433",
        "what": "The spinning skull on the menu screen.",
        "nodes": [("cherep", "prefix", True, "the skull mesh")],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [],
    },

    "ui_snd_woofer": {
        "cls": "wrUI_WOOFER",
        "src": "wr_ui.cpp @ 347429",
        "what": "The menu's sound-test speaker.",
        "nodes": [],
        "keys": [],
        "seqs": [],
        "actions": [],
        "notes": [],
    },
}


ALIASES = {
    "sfx_bsk_splash": "sfx_water_expl",
    "sfx_mcg_splash": "sfx_water_splash",
}


def get(cls):
    c = (cls or "").strip().lower()
    return SFX_CLASSES.get(ALIASES.get(c, c))


def known_classes():
    return sorted(SFX_CLASSES)


def required_nodes(cls):
    e = get(cls)
    if not e:
        return []
    return [(lit, m, why) for lit, m, req, why in e["nodes"] if req]


def optional_nodes(cls):
    e = get(cls)
    if not e:
        return []
    return [(lit, m, why) for lit, m, req, why in e["nodes"] if not req]


def node_matches(literal, match, name):
    n = (name or "").strip().lower()
    lit = (literal or "").strip().lower()
    if not lit:
        return False
    return n.startswith(lit) if match == "prefix" else n == lit


def keys_for(cls):
    e = get(cls)
    return list(e["keys"]) if e else []


def sections_for(cls):
    e = get(cls)
    if not e:
        return set()
    return set(s for s, _k, _g, _d, _w in e["keys"])


def key_type(cls, section, key):
    e = get(cls)
    if not e:
        return None
    sl, kl = (section or "").strip().lower(), (key or "").strip().lower()
    for s, k, g, _d, _w in e["keys"]:
        if s.lower() != sl:
            continue
        if k.lower() == kl:
            return g
        if k.endswith("9") and ".." in k:
            stem = k.split("..", 1)[0].rstrip("0123456789")
            if kl.startswith(stem) and kl[len(stem):].isdigit():
                return g
    return None


def describe(cls, width=76):
    e = get(cls)
    if not e:
        return []
    import textwrap
    out = ["%s  ->  %s" % (cls, e["cls"]), "  " + e["src"], ""]
    out += textwrap.wrap(e["what"], width, initial_indent="  ",
                         subsequent_indent="  ")
    if e["nodes"]:
        out += ["", "  NODES THE TEMPLATE MUST HAVE"]
        for lit, m, req, why in e["nodes"]:
            out.append("    %-24s %-6s %s"
                       % (lit, m, "required" if req else "optional"))
            out += textwrap.wrap(why, width, initial_indent="        ",
                                 subsequent_indent="        ")
    if e["keys"]:
        out += ["", "  SCRIPT KEYS"]
        for s, k, g, d, why in e["keys"]:
            out.append("    [%s] %-16s %-5s default %s" % (s, k, g, d))
            out += textwrap.wrap(why, width, initial_indent="        ",
                                 subsequent_indent="        ")
    if e["seqs"]:
        out += ["", "  ANIMATION SEQUENCES"]
        out += ["    " + s for s in e["seqs"]]
    out += ["", "  TURNED ON AND OFF BY: "
            + (", ".join(e["actions"]) if e["actions"]
               else "nothing - it runs from level load")]
    if e["notes"]:
        out += ["", "  WORTH KNOWING"]
        for n in e["notes"]:
            out += textwrap.wrap(n, width, initial_indent="    - ",
                                 subsequent_indent="      ")
    return out


def reference_lines():
    out = [
        "=" * 76,
        "  EFFECT AND SPECIAL-OBJECT CLASSES",
        "=" * 76,
        "",
        "Every entry here was read out of the engine, and the shipped .tpl",
        "files were used to check the reading.",
        "",
        "A class string has to match EXACTLY. entRegisterClass is called with",
        "its last argument set to 1 for every class below, which makes",
        "entCreate do a full compare instead of a prefix one, so a trailing",
        "space is a different class, which is to say no class at all.",
        "",
        "A MISSING NODE IS SILENT. Classes that handle the init message",
        "themselves just return when objFindName comes back empty; classes",
        "with a virtual ProcessINIT are called through dynDYNAMIC::ProcessMsg,",
        "which throws the return value away. Either way the entity exists, sits",
        "in the level and does nothing, and only sob_blade and sob_spike say so",
        "in the log. That is what Tools ▸ Validate level is checking for.",
        "",
        "exact  -- the node name must BE this, character for character",
        "prefix -- only the first characters are compared, so trailing &-flags",
        "          and suffixes are fine",
        "",
    ]
    for c in known_classes():
        out += ["-" * 76]
        out += describe(c)
        out += [""]
    return out
