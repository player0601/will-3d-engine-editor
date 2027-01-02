

ACTION_KEYS = {
    "objName": "s - what gets the command; objName_1, objName_2 ... for more. A missing number drops the rest",
    "cmd": "s - the command",
    "delay": "f - seconds to wait first",
    "isPartialName": "b - everything whose name starts with objName gets it",
    "nAction": "i - how many times this may run (left out: no limit)",
    "condNmbLocks": "i - runs only while the owner has exactly this many locks left",
    "s1_name": "s - sequence name or message id; any name after s1_ works",
    "s1_tempo": "s - music: soft | hard | fight",
    "s1_id": "s - text id for SHOW",
    "f1_time": "f - seconds the text of a SHOW stays",
    "b1_isLoop": "b - loop the sequence a START begins",
    "i1_n": "i - how many enemies a SPAWN sends",
}

SECTIONS = {
    "DOMAIN": ("Makes a mesh a trigger volume and gives it vertical extent.", {
        "height": "f - how far up from the footprint the volume reaches",
        "isExactIncl": "b - require the player fully inside, not just touching",
        "subDom%d": "s - child domains that count as part of this one",
    }, "a &dom mesh"),

    'STAGE_%d': ("One phase of an arena fight, on the &dom_arena domain. The "
                 "stages are numbered from 1 and the arena walks through them "
                 "as the fight is won.\n"
                 "Only two levels use it -- lev_1_3_rotunda (y = -15 then -1, "
                 "the floor that rises between waves) and lev_1_5_atrium "
                 "(y = 0 then 22, the minotaur fight moving up a storey). No "
                 "other key appears in either.", {
        "y": "f - the floor height this phase fights on",
        "objMarkup": "s - the markup object holding that phase's AI area; "
                     "lev_1_3_rotunda's STAGE_2 leaves it out and keeps the "
                     "previous one",
    }, "the &dom_arena domain mesh"),

    "IACTIVE": ("Gates anything: how many UNLOCKs it takes before it responds.", {
        "nmbLocks": "i - locks to clear before this activates (0 = live at once)",
        "isIActionEnabled": "b - whether the player can interact at all",
    }, "domain, SNIA or actor"),

    "TELEPORT": ("Moves the player to an anchor, or loads another level.", {
        "anchor": "s - destination SNIA instance in THIS level",
        "sceneName": "s - another .lg to load instead (level exit)",
        "nmbLocks": "i - locks before it will fire",
        "isLevelComplete": "b - count the level as finished on use",
        "isDelayed": "b - fade out before moving",
    }, "a &dom_tpt domain"),

    "AI_SPAWN": ("An enemy spawner / encounter. The core of any fight.", {
        "height": "f - how far above the domain the wave appears",
        "isFallBack": "b - the spawned enemies retreat when hurt",
        "oppClass": "s - enemy class to spawn (see CATALOG['enemies'])",
        "oppName": "s - TPL/model name when it differs from the class",
        "nSpawn": "i - TOTAL enemies this encounter will ever spawn",
        "nSpawnFirst": "i - how many appear at once at the start (default 1)",
        "nPoint": "i - how many places the game looks for inside the area",
        "isShowPoints": "i - 1 draws those places, for testing",
        "nKillComplete": "i - kills needed before ON_COMPLETE fires",
        "timeOppSpawn": "f - seconds between spawns",
        "timeAfterKill": "f - extra delay after a kill before the next spawn",
        "nMaxSimult": "i - cap on live enemies from this spawner",
        "nMaxSimultSame": "i - cap on live enemies of the SAME class",
        "distrib": "s - placement: even | formation | distant",
        "actorWayPoint": "s - SNIA the spawned enemies path toward",
        "isExplicit": "i - spawn exactly at the domain, no scatter",
        "areaMerge": "b - merge with an adjacent spawner's area",
        "ratio": "f - inside a wave (&eio_aiw): how often this spawner is picked against the others (default 10)",
    }, "a &dom_ai / &dom_spawn domain"),

    "STAGE_%d": ("One wave of a &dom_arena encounter (STAGE_1..STAGE_5).", {
        "y": "f - floor height for this wave",
        "objMarkup": "s - markup object naming the wave's spawn points",
    }, "a &dom_arena domain"),

    "DOM_VIS": ("Visibility portal: which other &dom_vis cells this one shows.", {
        "vis": "s - a visible cell; vis_1, vis_2 ... for more",
        "nvis": "s - explicitly NOT visible (nvis_1, nvis_2 ...)",
    }, "a &dom_vis domain"),

    "DOM_ACTION": ("A plain 'player entered' trigger that fires ON_ACTIVATE.", {
        "isActive": "b - live at level start",
        "isActOnce": "b - fire once then stop",
        "nmbLocks": "i - locks before it can fire",
    }, "a &dom_action domain"),

    "DOM_KILL": ("Kills whatever enters (lava, pits, crushers).", {
        "isNoPlr": "b - harm NPCs but not the player",
    }, "a &dom_kill domain"),

    "DOM_MSG": ("Puts a line of text on screen -- THE way a level talks to "
                "the player.", {
        "msg": 's - the STRING-TABLE ID, not the text. wrDOMAIN_MSG::Enter '
               '@0049E600 calls gsSTRINGS::GetStringId with it and shows '
               'nothing at all when the id is not in the table, so a literal '
               'sentence here is silently dropped. The same id is then handed '
               'to sncSOUND_DESCR::LinkData, so if a sound of that name '
               'exists it plays as the voice-over: one id, subtitle and '
               'speech. The line stays up for 1.5 seconds, and nothing is '
               'shown at all when the player has GameOpt/Subtitles off',
        "isShowOnce": "b - show it only on the first entry. The flag it sets "
                      "is checked on every Enter, so without it the line "
                      "comes back each time the player walks through",
    }, 'a &dom_msg domain -- the message shows when the player WALKS IN.\n'
       'To show one from a trigger instead, do not use this section at all: '
       'send SHOW to the message HUD, which every script can address by the '
       'name "msg" whether or not the level contains an object called that. '
       'The 48 shipped levels do it 43 times and never any other way:\n'
       '\n'
       '    [ON_ACTIVATE]\n'
       '    objName = "msg"\n'
       '    cmd     = "SHOW"\n'
       '    s1_id   = "LIN_P_find_key"\n'
       '    delay   = 1\n'
       '\n'
       'That block works in any command section, so it works on a &dom_act '
       "(lev_1_2_vase_temple's &dom_action_01 is exactly the above), on a "
       "pickup's [ON_COMPLETE] (lev_1_3_rotunda's shotgun says "
       'LIN_W_get_shotgun 0.2 s after you take it), or on a spawner. s1_id '
       'is the same string-table id [DOM_MSG] msg takes, delay is seconds '
       'before it appears, and f1_time -- used once, on lev_1_1_outdoora\'s '
       'Actor_money_02 -- holds it up for that many seconds instead of the '
       'usual 1.5.\n'
       'This section belongs to a &dom_msg and NOT &dom_secret, which is the '
       'third case: it hard-codes GAME_MSG_SECRET_FOUND and reads no sheet'),

    "DOM_SND": ("An ambient sound region.", {
        "fadeTime": "f - seconds to fade in/out at the boundary",
    }, "a &dom_snd domain"),

    "ON_COMPLETE": ("When it is finished: all kills done, item taken, thing broken, enemy dead, animation played to the "
                    "end.", ACTION_KEYS, "anything; more blocks are _1, _2 ... without a gap"),
    "ON_ACTIVATE": ("When it is switched on: a button pressed, a door starting to open, the player walking into a "
                    "&dom_act or &dom_vis, fire lit, a spawner's first enemy.", ACTION_KEYS,
                    "button, door, flame, portal, &dom_act, &dom_vis, &dom_ai"),
    "ON_DEACTIVATE": ("When it is switched off: a button back up, a door shut, the player leaving a &dom_act or "
                      "&dom_vis, fire out, a spawner that has sent its last enemy.", ACTION_KEYS,
                      "button, door, flame, portal, &dom_act, &dom_vis, &dom_ai, a wave"),
    "ON_START": ("When its animation starts, and for a spawner every time an enemy appears.", ACTION_KEYS,
                 "button, moving object, blade, &dom_ai"),
    "ON_STOP": ("When its animation stops.", ACTION_KEYS, "button, moving object, blade"),
    "ON_ACTION": ("Every kill of a spawner, every use of a teleport.", ACTION_KEYS, "&dom_ai, &dom_tpt"),
    "ON_LOCK": ("When its first lock is put on.", ACTION_KEYS, "anything"),
    "ON_UNLOCK": ("When its last lock comes off.", ACTION_KEYS, "anything with nmbLocks"),
    "ON_LOCK_CMD": ("Every LOCK it receives.", ACTION_KEYS, "anything"),
    "ON_UNLOCK_CMD": ("Every UNLOCK it receives, also while locks are left. Use condNmbLocks to choose which one.",
                      ACTION_KEYS, "anything"),
    'ON_ACTION_FRAME_"SEQ"_%d': ("At one frame of a named animation of its own.", ACTION_KEYS,
                                 "an animated actor; the quotes around the sequence name are needed"),

    "DOOR": ("A door actor. Its template must have OPEN and CLOSE sequences.", {
        "nmbLocks": "i - keys required", "isOneWay": "b - one side only",
        "isOpenOnce": "b - never re-closes", "radOpen": "f - auto-open radius",
        "isOpen": "b - start open", "isOpenForever": "b - never auto-close",
    }, "a door SNIA/actor"),

    "BUTTON": ("A lever/button. Template needs PUSH and POP sequences.", {
        "nmbLocks": "i - keys required", "isPushOnce": "b - latches after one use",
        "isCanShoot": "b - can be triggered by weapon fire",
    }, "a button SNIA/actor"),

    "DYNAMIC": ("A generic animated prop: lifts, gates, bridges, moving steps.", {
        "isStartAnim": "b - play at level load (No = wait for a trigger)",
        "isCycleAnim": "b - loop forever",
        "nmbLocks": "i - locks before it will play",
    }, "a dynamic SNIA/actor"),

    "DYN_PROP": ("Ground-placement flags for a dynamic prop.", {
        "PLACE_GROUND": "i - drop to the floor once at init",
        "PLACE_GROUND_EVERY_FRAME": "i - re-drop every frame",
        "PLACE_GROUND_ON_WATER": "i - snap to the water surface",
        "PLACE_GROUND_ORIGIN": "i - place by origin, not bbox",
    }, "a dynamic actor"),

    "TRAMPOLINE": ("Launches whoever steps on it.", {
        "height": "f - jump height / throw strength",
        "target": "s - SNIA to arc toward (omit to throw along facing)",
        "speedXZ": "f - horizontal speed when there is no target",
        "randShift": "f - random horizontal scatter",
    }, "a trampoline SNIA"),

    "ITEM": ("Pickup placement and behaviour.", {
        "isPlaceGround": "b - default YES, and it is the switch for "
                 "`height` as well. itemITEM::ProcessINIT "
                 "@0053E4B0 raises flag 0x2 for it, and "
                 "ProcessINIT_LEVEL applies `height` only "
                 "while that flag is up -- so No means the "
                 "pickup is neither dropped to the floor nor "
                 "floated above its anchor, it stays exactly "
                 "where it was placed",
        "isMoveUponUnlock": "b - when the last lock comes off it jumps to whoever unlocked it",
        "isRotated": "b - spin in place (default Yes)",
        "nmbPicks": "i - locks: hidden until it was unlocked that often, then it jumps to whoever did it",
        "sfxName": "s - sparkle effect TPL (default sfx_item)",
        "height": "f - how far above its anchor it floats, default "
          "0.95; applied once at INIT_LEVEL and only when "
          "isPlaceGround is on",
        "heightDisp": "f - bob amplitude (default 0.6)",
    }, "an item SNIA"),

    "DESTROY": ("Makes a prop destructible.", {
        "damage": "f - blast damage dealt when it breaks",
        "iniSpeed": "f - speed the pieces fly off with",
        "iniMomentum": "f - and how hard they spin",
        "isPlaceGround": "b - sit on the floor",
    }, "a barrel/vase/tripod SNIA"),

    "NICHE": ("A breakable wall niche that shatters into pieces.", {
        "distFromEdge": "f - inset of the break line",
        "nPiece": "i - debris pieces produced",
        "tex": "s - debris texture",
        "SoundBreak": "s - break sound",
        "SoundBreakRadMin": "f - sound min distance",
        "SoundBreakRadMax": "f - sound max distance",
    }, "a sob_niche SNIA"),

    "ALTAR": ("The trading altar: two lightning emitters and a fireball.", {
        "isNoTop": "b - no upper column. wrsfxALTAR::ProcessINIT @0045C440 "
                   "otherwise needs a node called emitter_top and hangs the "
                   "short, fast emitter on it; with isNoTop it hides "
                   "top_dummy instead and only the lower column runs",
        "isStartSFX": "b - the effect is already running when the level "
                      "loads, rather than waiting to be switched on",
        "sourceName": "s - the instance the fireball is thrown FROM. "
                      "Missing or not found, the throw starts at the origin "
                      "at height 5",
        "sourceHeight": "f - added to that instance's Y",
    }, "an sfx_altar SNIA. The template's emitter_top and emitter_bottom are "
       "EMISSION VOLUMES, not geometry: ProcessINIT calls SetStateProcYes "
       "with the hidden bit on both, so the engine never draws them and "
       "neither does this editor"),

    "RENDER": ("Cut. The engine has no reader for this section.", {
        "detailDistOff": "f - meant to drop the detail texture past this "
                         "distance",
    }, "nothing. One object in the shipped game carries it -- "
       "postam_vaza_01 in lev_1_5_atrium, with detailDistOff = 20 -- and no "
       "code anywhere asks a sheet for [RENDER] or for detailDistOff, so it "
       "is left over from an earlier editor. It is listed here so the "
       "validator stops calling it a typo; it still does nothing"),

    "CINEMA": ("A cutscene. Plays a slice of the level's camera path.", {
        "nmbLocks": "i - locks before it plays (shipped shots use 1)",
        "isSuspendAction": "i - 1 stops the game while it plays, 0 lets it run",
    }, "a cinema template; the FRAME_%d blocks go alongside"),

    "FRAME_%d": ("What happens at one frame of a cutscene. [FRAME_LAST] is the last one. Up to ten of a kind: "
                 "command_, command_1_, command_2_ ...", {
        "fade_FrameLen": "i - fade length in frames (0 = cut)",
        "fade_IsOut": "b - Yes = fade out, No = fade in",
        "command_objName": "s - object to command at this frame",
        "command_cmd": "s - the command",
        "command_b1_isSkipAnim": "b - skip the target's animation",
        "create_Actor": "s - name of the actor to make",
        "create_ClassName": "s - its class", "create_TplName": "s - its model",
        "destroy_Actor": "s - actor to take away",
        "animate_Actor": "s - actor that plays an animation", "animate_SeqName": "s - which one",
        "constraint_Actor": "s - actor to fasten", "constraint_ActorTo": "s - to this actor",
        "constraint_ObjTo": "s - on this part of it",
        "sound_Actor": "s - actor the sound comes from", "sound_Obj": "s - and which part of it",
        "sound_name": "s - the sound",
        "music_Name": "s - music track (the game ignores it; use a sound)",
        "camera_cut_": "i - hard cut to the camera's place at this frame",
    }, "a cinema template's sheet"),

    "KATAPULT": ("A catapult prop that throws the player.", {
        "height": "f - apex of the throw, like [TRAMPOLINE] height",
        "target": "s - instance to land the player on",
    }, "a sob_katapult SNIA"),
    "SOB_BLADE": ("A swinging blade trap.", {
        "killRangeMin": "f - nearest the blade kills at",
        "killRangeMax": "f - and the farthest",
        "killArea": "s - a domain or object whose volume is the kill zone, instead of a range",
        "trackObj": "s - the node that actually swings; the rest of the actor stays put",
        "isForwAxisX": "b - the blade travels along local X rather than Z",
        "isForwAxisY": "b - or along local Y",
        "isUseAxisX": "b - same as isForwAxisX",
        "isUseAxisY": "b - same as isForwAxisY",
    }, "an S3DActor_blade SNIA. lev_1_3_rotunda has forty of them and none "
       "carries a key, so the section is a marker: the behaviour is all in "
       "the class"),

    "SOB_SPIKE": ("A spike trap.", {
        "killRange": "f - how far the spikes reach",
    }, "a sob_spike SNIA"),
    "GRASS": ("Grass scatter parameters.", {
        "count": "i - how many blades to scatter over the object",
        "scaleMin": "f - smallest blade",
        "scaleMax": "f - largest",
    }, "a sob_grass SNIA"),
    "TRA_BUTTON": ("One rune button of a trading altar.", {
        "nameEffect": 's - which power the rune buys: "quad_damage", '
                      '"unholy_armor" or "slow_motion". Each costs 50 gold and lasts 30 seconds. '
                      'quad_damage: weapons do 4 times the damage. unholy_armor: nothing hurts '
                      'you except falls, drowning, death areas, blades and spikes. slow_motion: '
                      'the world runs at a quarter of its speed, you do not',
    }, "a sob_tra_button SNIA"),

    "AI_PROP": ("Per-enemy behaviour tuning.", {
        "nmbLocks": "i - GetInt; unlocks needed before this enemy activates",
        "isStatue": "b - stand frozen as a statue until triggered",
        "isSniper": "b - hold position and shoot from range",
        "isNiche": "b - spawn out of a wall niche",
        "isNoSFXAppear": "b - skip the spawn-in effect",
        "isWayPTurn": "b - turns to face the player while it acts (aiNPC_WR::PostThink calls OrientTowardsPlayer; used once, lev_1_3_rotunda)",
        "isFallBack": "b - retreat when hurt",
        "isAltarOpp": "b - this is an altar-arena opponent",
        "navArea": "s - domain the enemy is allowed to walk in",
        "navBanCross": "s - domain it must not cross",
        "actorWayPoint": "s - SNIA to path toward",
        "size": "f - scale",
        "navArea": "s - mesh the enemy is allowed to move in (the bosses "
                   "need one)",
        "isPlrNoVisibility": "b - ignores the player until triggered",
        "area": "s - bounding object for a flyer (ai_bird)",
        "isNiche": "b - hidden until triggered; same as the _niche suffix",
        "heightUpTester": "f - step-up probe height",
        "Aiming": 's - "Plain" aims straight at the player without leading the shot',
        "ObstAvoid": "b - walk around obstacles",
        "radActivate": "f - how close the player must come before it wakes up",
        "radActivateBack": "f - the same behind its back",
        "radCDT": "f - its size for bumping into things",
        "timeIdleAfterSpawn": "f - seconds it stands still after it appears",
        "timeLifeBall": "f - ai_atlas: seconds his ball rolls",
    }, "an ai_* SNIA"),
    "AI_SKEL": ("Skeleton-specific tuning.", {
        "isSword": "i - 0 spear, 1 sword, 2 the kamikaze variant. The class suffix does the same job: _spear, _sword, _kamik",
    }, "an ai_skel* SNIA"),
    "AI_MINO": ("Minotaur-specific tuning.", {
        "isRed": "b - the red (blood) minotaur; same as the _gen2 suffix",
        "isRegen": "b - default YES. aiMINO::ParseNameClass @00448780 reads "
                   "it with GetBool and, when it comes back NO, clears "
                   "flag 0x200. That flag is what ProcessCDT tests: with it "
                   "set a heavy enough hit goes to aiMINO::Explode, which "
                   "gibs the body and posts the death message the red "
                   "minotaurs come out of. isRegen = No leaves the hit on "
                   "the ordinary blood-and-die path, so the minotaur stays "
                   "dead and nothing smaller gets up",
    }, "an ai_mino SNIA. The name suffixes do some of the same work: _gen2 "
       "means isRed, _statue means [AI_PROP] isStatue, _atrium picks the "
       "atrium variant"),
    "AI_MEDUSA": ("Medusa-specific tuning.", {
        "navHeight": "s - mesh whose height she flies at",
    }, "the ai_medusa SNIA"),
    "AI_TIGER": ("Tiger/lion-specific tuning.", {
        "isArena": "b - GetBool; this one is an arena opponent rather than a free-roaming animal",
    }, "an ai_tiger / ai_lion SNIA"),

    "WATER": ("A water or lava SURFACE: waves, scroll, animated textures.", {
        "height": "f - the surface's Y",
        "size": "f - overall scale of the wave pattern",
        "maxAmp": "f - vertex wave height (0 = flat)",
        "freqXZ": "f - wave spatial frequency",
        "freqTime": "f - wave speed",
        "maxDistUpdate": "f - stop animating past this distance",
        "isFixBoundary": "b - pin the mesh edge to the shore",
        "fixDistance": "f - boundary pin falloff",
        "maxAmpUV": "f - UV wobble amount",
        "freqXZUV": "f - UV wobble frequency",
        "freqTimeUV": "f - UV wobble speed",
        "scrollUSpeedBase": "f - base texture scroll U",
        "scrollVSpeedBase": "f - base texture scroll V",
        "scrollUSpeedDet": "f - detail scroll U",
        "scrollVSpeedDet": "f - detail scroll V",
        "nameTexBase": "s - animated base texture stem",
        "nTexBase": "i - base frame count",
        "texAnimTimeBase": "f - seconds per base cycle",
        "nameTexDet": "s - detail texture stem",
        "nTexDet": "i - detail frame count",
        "texAnimTimeDet": "f - seconds per detail cycle",
        "isAdditiveDet": "b - additive detail pass",
    }, "a water/lava mesh's own sheet"),

    "LAVA": ("The fireball emitter layered on a lava surface.", {
        "nameEmitter": "s - sub-object whose faces launch blobs",
        "count": "i - blobs per event", "countDisp": "i - random extra",
        "countSrcPoly": "i - source polys sampled",
        "speedXZ": "f - horizontal launch speed",
        "speedY": "f - vertical launch speed",
        "speedYDisp": "f - vertical randomness",
        "time": "f - seconds between launches",
    }, "a lava mesh"),

    "FOG": ("Ground fog over a surface.", {
        "gamma": "f - brightness curve of the fog",
        "isGround": "b - ground-hugging fog", "color": "col - r, g, b",
        "depth": "f - thickness", "nearIntensity": "f", "farIntensity": "f",
        "farDist": "f", "isApplyNoise": "b", "freqXZ": "f", "freqTime": "f",
        "noisePercent": "f", "windSpeed": "f", "farNoiseScale": "f",
    }, "a water/lava mesh, or a &dom volume"),

    "FLAME": ("A torch / fire effect. Attach to an sfx_flame instance whose "
              "template has a node named FLAME*.", {
        "isLight": "I - cast a flickering spot light. READ WITH GetInt, so it "
                   "must be a NUMBER: isLight=1. `isLight=Yes` silently fails "
                   "to parse and no light is created.",
        "isDayNight": "I - gate for the sparks, the smoke, `size` and "
                      "`isStartSFX`. Also GetInt, so isDayNight=1. Without it "
                      "the flame is the sprite only.",
        "size": "f - scales the spark and smoke emitters and the light radius "
                "(radius = size x 5). Only read when isDayNight is set.",
        "isStartSFX": "b - burning at level start. GetBool, so Yes works. Only "
                      "read when isDayNight is set.",
        "lightDistOff": "f - distance at which the light stops being applied. "
                        "Only read when isLight parsed.",
        "exclude_%d": "s - up to NINE object names (exclude_1 .. exclude_9) "
                      "that this flame's light must NOT light. Resolved with "
                      "objFindName against the whole scene.",
    }, "a prop SNIA (sfx_flame)"),

    "UI_PROP": ("Marks a UI template node as 3D rather than a flat overlay. "
                "ui.lg puts it on every logo, the parchment and the skull.", {
        "obj3D": "b - draw this node as 3D geometry inside the UI",
    }, "a node inside a UI template"),

    "SOUND": ("A sound attached to an object or animation.", {
        "action": "s - the command that fires it, e.g. \"UNLOCK\"",
        "isRandDelay": "b - scatter the delay instead of using it exactly",
        "name": "s - sound name", "isInfLoop": "b - loop forever",
        "isSkipSame": "b - don't restart if already playing",
        "isStartPlay": "b - play at level start",
        "animSeq": "s - play when THIS sequence runs",
        "actionFrame": "i - frame within that sequence to fire on",
        "delay": "f - milliseconds",
    }, "any object; SOUND_1, SOUND_2 ... for more"),

    "SOUND_DOM": ("An ambience a DOMAIN turns on while the player is inside "
                  "it. The domain is the trigger; this names what it plays.\n"
                  "Both shipped uses set isMusic=1 and name a streamed track "
                  "rather than a 3D sample, which is why the name is not one "
                  "of the sounds/music tracks [MUSIC] accepts -- it is a "
                  "sound-descriptor name, resolved the same way [SOUND] name "
                  "is.", {
        "name": "s - the sound descriptor to play",
        "isMusic": "b - stream it as music instead of placing it in the world",
    }, "a &dom_snd domain mesh (one that also carries [DOMAIN])"),

    "SOUND_CHN": ("Distance falloff for the object's sounds.", {
        "minDist": "f - full volume within this", "maxDist": "f - silent past this",
        "followObj": "s - sub-object the sound tracks",
        "isDisable3D": "b - play flat, not positioned",
        "isRandNext": "b", "isRandPos": "b", "isNoMuteHidden": "b",
    }, "any object that has a [SOUND]"),

    "LIGHTING": ("Per-object lighting coefficients.", {
        "kA": "f - ambient factor", "kD": "f - diffuse factor",
        "isSource": "b - this object is treated as a light source",
    }, "a mesh"),

    "AI_STATUE": ("A statue enemy that is already standing there.", {
        "isActive": "b - default YES. aisPERSEUS::ProcessINIT reads it with "
                    "GetBool and passes it straight to "
                    "wrsfxPERSEUS::Enable, so this is the switch for the "
                    "statue's own effect, not for the enemy",
    }, "an ai_perseus / ai_sphinx SNIA. Note that what makes an ORDINARY "
       "enemy start as a statue is [AI_PROP] isStatue, which is a different "
       "key in a different section"),

    "LOD": ("How far away the template drops to a cheaper model.", {
        "distLODAnim": "f - past this the instance stops animating as well as dropping detail",
        "maxDist": "f - past this it draws the least detailed member",
        "distLODOffAnimBlend": "f - past this animations switch without blending",
        "distLODOffMatrModel": "f - past this parts stop moving on their own",
        "gamma": "f - how the levels are spaced between here and there; "
                 "below 1 switches early, above 1 holds the good one longer",
    }, "a TEMPLATE, and usually per-node: a model with two &lod heads has "
       "two [LOD] sheets, one on each. lodLOD reads them at 93245"),

    "RIGID": ("Which node shatters when the thing is destroyed.", {
        "objShatter": "s - the node to break into pieces. rgdSHATTER reads "
                      "it at 221420; ai_atlas names Atlas_HR_&lod and "
                      "ai_diskobolus names Discobol_&lod",
    }, "a TEMPLATE"),

    "ENT_STATE": ("Entity state bits, set from the sheet rather than in "
                  "code.", {
        "ENT_ST_FIREABLE": "i - the thing can be shot at",
    }, "a TEMPLATE; ai_sphinx is the one in the shipped data"),

    "PROJ_SHD": ("Real-time projected shadow (actors, not the baked lightmap).", {
        "isCast": "b - cast a shadow", "isSource": "b - act as the shadow source",
        "maxDist": "f - stop casting past this", "maxDistAbove": "f",
        "color": "col - shadow tint",
    }, "an actor or a light"),

    "BLINK_LIGHT": ("Makes a light flicker.", {
        "type": "s", "period": "f", "stayOn": "f", "stayOff": "f",
        "offset": "f", "noiseFreq": "f", "isAddShine": "i",
    }, "a light"),

    "MIRROR": ("Turns a surface into a mirror.", {
        "isMirror": "i - 1 to enable", "color": "col - tint",
        "priority": "i - draw order", "isClipping": "i", "isRefProjShd": "i",
    }, "a mesh"),

    "PORTAL": ("Shows another actor's view on a surface.", {
        "isStartSFX": "b - sfx_portal: already open when the level loads",
        "tex": "s - the texture the portal surface draws",
        "isPortal": "i - 1 to enable", "actor_name": "s - the viewpoint SNIA",
        "color": "col - tint", "priority": "i",
    }, "a mesh"),

    "REFLECTION": ("Presence enables planar reflection on a water surface.", {
        "tex": 's - the environment map to reflect, e.g. '
               '"em_reflect_em_atrium_pool"',
        "blendType": 's - how it goes over the diffuse; the levels use "add"',
        "blendCoeff": "f - how strong, 0..1",
        "sphRadius": "f - radius of the sphere the map is projected from",
        "gamma": "f - brightness curve of the reflection",
    }, "a water mesh"),
    "CAUSTICS": ("Presence enables caustics on a surface.", {
        "minDist": "f - nearest distance the caustic pattern is drawn at",
        "maxDist": "f - and the farthest; past it the surface is plain",
        "isDistBBox": "b - measure those distances to the object's BOX rather than to its origin",
        "density": "f - how tightly the pattern repeats",
        "timePeriod": "f - seconds for one loop of the animation",
    }, "a water mesh"),
    "SPECULAR": ("Specular highlight parameters.", {
        "isSource": "b - this instance is the specular highlight's source (GetBool, in the same InstLoadNotify pass as [LIGHTING])",
    }, "a mesh"),
    "PTE_SHADER": ("Attaches a programmable-texture shader.", {
        "type": 's - which shader; the shipped levels only use "fog"',
        "isGround": "b - hug the ground rather than fill the volume",
        "color": "col - r, g, b",
        "depth": "f - how deep the layer is",
        "nearIntensity": "f - strength at the near edge",
        "farDist": "f - distance the far strength applies at",
        "farIntensity": "f - strength there",
        "isApplyNoise": "b - break it up with noise",
        "noisePercent": "f - how much of it is noise",
        "farNoiseScale": "f - noise size at distance",
        "freqXZ": "f - how fast it varies across the ground",
        "freqTime": "f - and over time",
        "windSpeed": "f - drift speed",
    }, "a mesh"),
    "RIPPLE": ("Presence marks a ripple region.", {
        "SCALE": "f - size of the rings", "COLOR": "col - their colour", "PART_COLOR": "col - colour of the splash",
        "SMOKE": "i - being there adds the haze, whatever the number",
    }, "a water mesh"),
    "RUNWAY_LIGHT": ("A row of lamps that flash one after the other.", {
        "nLight": "i - how many (default 10)", "timeOn": "f - seconds each one is on (default 0.5)",
        "between": "i - only for the editor: extra lamps between two points", "back": "i - only for the editor: there and back",
        "round": "i - only for the editor: rounded path",
    }, "a runway light SNIA"),
    "SHINE": ("The always-on glow of a flare actor.", {
        "isOn": "b", "size": "f", "color": "col", "texture": "s",
    }, "a flare SNIA"),
    "FLARE": ("The animated lens-flare element.", {
        "isOn": "b", "minSize": "f", "maxSize": "f",
        "minColor": "col", "maxColor": "col",
    }, "a flare SNIA"),

    "DAY_NIGHT": ("Restricts an object to day or night.", {
        "isDayNight": "i - GetInt, not GetBool: the light follows the level's day/night cycle",
        "isFlare": "i - GetInt; draw a lens flare for it",
        "isDay": "i", "isNight": "i",
        "dayTime": "f - level sheet: length of the day", "nightTime": "f - of the night",
        "transTime": "f - of the change between them", "curTime": "f - where in the cycle the level starts",
    }, "any object"),
    "COLL": ("Collision voxeliser parameters for an actor.", {
        "gridSize": "f", "maxNVox": "i", "seqName": "s", "time": "f",
    }, "an actor"),
    "ANIM_PROP": ("Binds a template to a behaviour class. Without nameClass an "
                  "embedded actor is inert geometry.", {
        "nameClass": "s - the registered entity class to instantiate",
        "ANIM_ST_EXCLUDE_HH": "b - GetBool; keep this instance out of the "
                              "hit-hierarchy pass",
        "ANIM_ST_IGNORE_CDT_ALWAYS": "i - 1: nothing ever collides with it",
        "scale": "f - uniform scale", "renderOff": "f - stop drawing past this",
        "cdtRootObj": "s - sub-object used as the collision root",
        "cdtEnclosRootObj": "s - enclosing collision hull",
        "constraintActor": "s - actor this one is parented to",
        "constraintObj": "s - sub-object to attach to",
        "isExactCDT": "b - per-polygon collision",
    }, "a template's own sheet"),
    "MUSIC": ("The level's music set. Global scene sheet.", {
        "soft / softMusic": "s - calm track", "hard / hardMusic": "s - tense track",
        "fight / fightMusic": "s - combat track",
        "cur / curMusic": "s - which tempo to start on: soft | hard | fight",
    }, "the level's global (1E 02) sheet"),
}


def section_base(name):
    import re as _re
    n = (name or "").strip()
    n = _re.sub(r'_\d+$', '', n)
    n = _re.sub(r'^(ON_ACTION_FRAME)(_\d+)*_"[^"]*"(_\d+)*$', r'\1', n)
    n = _re.sub(r'^(FRAME)_(\d+|LAST)$', r'\1', n, flags=_re.I)
    n = _re.sub(r'^(STAGE)_\d+$', r'\1', n)
    return n


IACTION_SLOTS = {
    "i1_": "i", "i2_": "i",
    "f1_": "f", "f2_": "f",
    "b1_": "b", "b2_": "b",
    "s1_": "s",
}

IACTION_SECTIONS = {
    "ON_ACTION", "ON_ACTION_FRAME", "ON_ACTIVATE", "ON_DEACTIVATE",
    "ON_COMPLETE", "ON_START", "ON_STOP", "ON_LOCK", "ON_UNLOCK", "ON_LOCK_CMD", "ON_UNLOCK_CMD",
}

DEAD_KEYS = {
    ("AI_SPAWN", "nspawnstart"): "nSpawnFirst", ("AI_SPAWN", "nstartspawn"): "nSpawnFirst",
    ("AI_SPAWN", "nmaxspawn"): "nMaxSimult", ("TELEPORT", "isconnector"): "", ("TELEPORT", "scene"): "sceneName",
    ("DOOR", "iskey"): "nmbLocks", ("DOOR", "visdomname"): "", ("AI_PROP", "walk_domain"): "navArea",
    ("MUSIC", "figthmusic"): "fightMusic",
}


def iaction_slot_type(section, key):
    if section_base(section or "").upper() not in IACTION_SECTIONS:
        return None
    k = (key or "").strip().lower()
    for pref, t in IACTION_SLOTS.items():
        if k.startswith(pref):
            return t
    return None


KNOWN_SECTIONS = set()
for _k in SECTIONS:
    KNOWN_SECTIONS.add(_k.split("_%d")[0].split('_"')[0].upper())
KNOWN_SECTIONS |= {
    "FRAME", "STAGE", "ON_ACTION_FRAME", "ON_UNLOCK_CMD",
    "SOUND1", "SOUND_DOM", "AI_CENT", "AI_BIRD", "AI_GLAD",
}
del _k


ENGINE_IGNORES = {
    "RENDER": "cut before release; only postam_vaza_01 in lev_1_5_atrium "
              "still carries one",
}


QUOTE_EXEMPT = {
    ("NICHE", "soundbreak"),
}


INT_ONLY_KEYS = {
    ("FLAME", "islight"),
    ("FLAME", "isdaynight"),
    ("DOOR", "nmblocks"),
    ("DYNAMIC", "nmblocks"),
    ("IACTIVE", "nmblocks"),
    ("CINEMA", "nmblocks"),
    ("COLL", "maxnvox"),
    ("NICHE", "npiece"),
    ("GRASS", "count"),
    ("LAVA", "count"),
    ("SOUND", "delay"),
    ("SOUND", "time"),
    ("DAY_NIGHT", "isflare"),
}


TPL_SECTIONS = {
    "door":           ["DOOR", "SOUND_CHN", "SOUND", "SOUND_1",
                       "ON_ACTIVATE", "ON_DEACTIVATE", "IACTIVE"],
    "button":         ["BUTTON", "ON_ACTIVATE", "SOUND_CHN", "SOUND",
                       "SOUND_1", "ON_DEACTIVATE", "ON_START"],
    "dynamic":        ["DYNAMIC", "SOUND_CHN", "SOUND", "SOUND_1",
                       "ON_ACTION_FRAME", "IACTIVE", "ON_UNLOCK"],
    "cinema":         ["CINEMA", "FRAME"],
    "water":          ["WATER", "FOG", "CAUSTICS", "REFLECTION"],
    "lava":           ["WATER", "LAVA", "FOG"],
    "sob_niche":      ["NICHE", "IACTIVE"],
    "sob_tra_button": ["TRA_BUTTON"],
    "sob_tra_altar":  ["COLL"],
    "sob_grass":      ["GRASS"],
    "sob_katapult":   ["DYNAMIC", "KATAPULT"],
    "sob_spike":      ["DYNAMIC", "SOB_SPIKE", "ON_ACTION_FRAME",
                       "SOUND_CHN", "SOUND"],
    "sfx_waterfall":  ["SOUND_CHN", "SOUND"],
}

TPL_KEYS = {
    "DOOR": [
        ("nmbLocks", "int", "locks that must be opened first; 0 = unlocked"),
        ("isOpenOnce", "bool", "opens once and stays open"),
        ("radOpen", "float", "how close the player must get to trigger it"),
        ("isOpenForever", "bool", "never closes again"),
        ("isOneWay", "bool", "opens from one side only"),
    ],
    "BUTTON": [
        ("isPushOnce", "bool", "can only be pressed once"),
    ],
    "DYNAMIC": [
        ("isStartAnim", "bool", "play its animation from level start"),
        ("isCycleAnim", "bool", "loop that animation"),
        ("nmbLocks", "int", "locks that must be opened first"),
    ],
    "IACTIVE": [
        ("nmbLocks", "int", "locks before this becomes interactive"),
    ],
    "CINEMA": [
        ("nmbLocks", "int", "locks before the cutscene can play"),
    ],
    "NICHE": [
        ("distFromEdge", "float", "how far the breakable sits from the edge"),
        ("nPiece", "int", "debris pieces spawned when it breaks"),
        ("tex", "str", "debris texture"),
        ("SoundBreak", "str", "sound played on break"),
        ("SoundBreakRadMin", "float", "sound falloff, near"),
        ("SoundBreakRadMax", "float", "sound falloff, far"),
    ],
    "TRA_BUTTON": [
        ("nameEffect", "str", '"quad_damage" | "unholy_armor" | "slow_motion"'),
    ],
    "KATAPULT": [
        ("height", "float", "launch height"),
        ("target", "str", "instance to launch the player at"),
    ],
    "SOB_SPIKE": [
        ("killRange", "float", "lethal radius"),
    ],
    "GRASS": [
        ("count", "int", "blades to scatter"),
        ("scaleMin", "float", "smallest blade"),
        ("scaleMax", "float", "largest blade"),
    ],
    "COLL": [
        ("maxNVox", "int", "collision voxel budget"),
        ("gridSize", "float", "voxel size"),
        ("seqName", "str", "sequence the collision follows"),
        ("time", "float", "time within that sequence"),
    ],
    "WATER": [
        ("maxAmp", "float", "wave height"),
        ("freqXZ", "float", "wave frequency across the surface"),
        ("freqTime", "float", "wave speed"),
        ("maxDistUpdate", "float", "stop animating beyond this distance"),
        ("maxAmpUV", "float", "texture-distortion amplitude"),
        ("freqXZUV", "float", "texture-distortion frequency"),
        ("freqTimeUV", "float", "texture-distortion speed"),
    ],
    "LAVA": [
        ("nameEmitter", "str", "domain object the bubbles spawn in"),
        ("speedY", "float", "upward speed"),
        ("speedYDisp", "float", "upward speed spread"),
        ("speedXZ", "float", "sideways speed"),
        ("count", "int", "particles per burst"),
        ("countDisp", "int", "burst-size spread"),
        ("time", "float", "seconds between bursts"),
    ],
    "FOG": [
        ("color", "raw", "r, g, b (0-255)"),
        ("depth", "float", "fog thickness"),
        ("nearIntensity", "float", "density at the near plane"),
        ("farIntensity", "float", "density at farDist"),
        ("farDist", "float", "distance the far intensity is reached at"),
        ("isGround", "bool", "ground fog rather than global"),
        ("isApplyNoise", "bool", "animate it with noise"),
    ],
    "CAUSTICS": [
        ("minDist", "float", "nearest distance the effect draws at"),
        ("maxDist", "float", "farthest"),
        ("isDistBBox", "bool", "measure distance to the bounding box"),
        ("density", "float", "pattern density"),
        ("timePeriod", "float", "cycle length"),
    ],
    "REFLECTION": [
        ("tex", "str", "reflection map"),
        ("blendCoeff", "float", "how strong the reflection is"),
        ("blendType", "str", '"add" or "mul"'),
        ("sphRadius", "float", "sphere-map radius"),
    ],
    "SOUND_CHN": [
        ("minDist", "float", "full volume within this distance"),
        ("maxDist", "float", "silent beyond it"),
        ("followObj", "str", "node the sound is emitted from"),
    ],
    "SOUND": [
        ("name", "str", "sound name; nothing else in the block is read "
                        "without it"),
        ("animSeq", "str", "sequence that triggers it, e.g. \"OPEN\""),
        ("isInfLoop", "bool", "loop while the sequence plays"),
        ("isSkipSame", "bool", "do not restart if already playing"),
        ("isRandDelay", "bool", "randomise the delay"),
        ("volume", "float", "0..1"),
        ("delay", "int", "milliseconds before it starts"),
        ("actionFrame", "int", "frame within the sequence to fire on"),
    ],
    "ITEM": [
        ("isPlaceGround", "bool", "drop the pickup onto the floor below it "
                                  "instead of leaving it where the anchor is"),
    ],
    "TRAMPOLINE": [
        ("height", "float", "how high it throws the player"),
        ("target", "str", "instance to land on; omit to go straight up"),
        ("randShift", "float", "random spread on the landing point"),
    ],
    "PORTAL": [
        ("tex", "str", "the portal's surface texture"),
        ("color", "raw", "r, g, b - or a, r, g, b with FOUR numbers"),
    ],
    "ON_ACTIVATE": [
        ("cmd", "str", '"ACTIVATE" | "DEACTIVATE" | "TOGGLE" | "UNLOCK" | '
                       '"PUSH" | "POP"'),
        ("objName", "str", "instance the command is sent to; objName_1, "
                           "objName_2 ... for more"),
    ],
}
TPL_KEYS["SOUND_1"] = TPL_KEYS["SOUND"]
TPL_KEYS["SOUND1"] = TPL_KEYS["SOUND"]
TPL_KEYS["ON_DEACTIVATE"] = TPL_KEYS["ON_ACTIVATE"]
TPL_KEYS["ON_START"] = TPL_KEYS["ON_ACTIVATE"]
TPL_KEYS["ON_UNLOCK"] = TPL_KEYS["ON_ACTIVATE"]
TPL_KEYS["ON_ACTION_FRAME"] = TPL_KEYS["ON_ACTIVATE"]

for _sec, _rows in list(TPL_KEYS.items()):
    for _k, _kind, _n in _rows:
        if _kind == "int":
            INT_ONLY_KEYS.add((_sec.upper(), _k.lower()))
del _sec, _rows, _k, _kind, _n


TPL_SCRIPT_TEMPLATES = {
    "Door - proximity, opens and closes": (
        '[DOOR]\n'
        'nmbLocks = 0\n'
        'isOpenOnce = 0\n'
        'radOpen = 20\n'
        '\n'
        '[SOUND_CHN]\n'
        'minDist = 20\n'
        'maxDist = 60\n'
        '\n'
        '[SOUND]\n'
        'name = "object_door_1"\n'
        'isInfLoop = 1\n'
        'isSkipSame = 1\n'
        'animSeq = "OPEN"\n'
        '\n'
        '[SOUND_1]\n'
        'name = "object_door_1"\n'
        'isInfLoop = 1\n'
        'isSkipSame = 1\n'
        'animSeq = "CLOSE"\n'
    ),
    "Door - locked, opened by a key or button": (
        '[DOOR]\n'
        'nmbLocks = 1\n'
        'isOpenOnce = 1\n'
        'radOpen = 10\n'
        '\n'
        '[SOUND_CHN]\n'
        'minDist = 20\n'
        'maxDist = 60\n'
        '\n'
        '[SOUND]\n'
        'name = "object_gates_open"\n'
        'isInfLoop = 1\n'
        'isSkipSame = 1\n'
        'animSeq = "OPEN"\n'
    ),
    "Door - one-way, stays open": (
        '[DOOR]\n'
        'nmbLocks = 0\n'
        'isOpenOnce = 0\n'
        'radOpen = 20\n'
        'isOneWay = 1\n'
        'isOpenForever = 1\n'
    ),
    "Button - press once, unlocks something": (
        '[BUTTON]\n'
        'isPushOnce = 1\n'
        '\n'
        '[ON_ACTIVATE]\n'
        'objName = "NAME_OF_THE_LOCKED_THING"\n'
        'cmd = "UNLOCK"\n'
        '\n'
        '[SOUND_CHN]\n'
        'minDist = 20\n'
        'maxDist = 60\n'
        '\n'
        '[SOUND]\n'
        'name = "object_lever"\n'
        'isInfLoop = 1\n'
        'isSkipSame = 1\n'
        'animSeq = "PUSH"\n'
    ),
    "Dynamic prop - animates on a loop": (
        '[DYNAMIC]\n'
        'isStartAnim = 1\n'
        'isCycleAnim = 1\n'
        'nmbLocks = 0\n'
    ),
    "Dynamic prop - still until triggered": (
        '[DYNAMIC]\n'
        'isStartAnim = No\n'
        'isCycleAnim = No\n'
        'nmbLocks = 1\n'
    ),
    "Breakable niche": (
        '[NICHE]\n'
        'distFromEdge = 0\n'
        'nPiece = 15\n'
        'tex = "kirp_kucha"\n'
        '\n'
        '[IACTIVE]\n'
        'nmbLocks = 1\n'
    ),
    "Water surface": (
        '[WATER]\n'
        'maxAmp = 1\n'
        'freqXZ = 0.5\n'
        'freqTime = 0.2\n'
        'maxDistUpdate = 60.0\n'
    ),
    "Altar rune button": (
        '[TRA_BUTTON]\n'
        'nameEffect = "quad_damage"\n'
    ),
}


def tpl_sections_for(cls):
    first = TPL_SECTIONS.get((cls or "").strip().lower(), [])
    rest = sorted(s for s in TPL_KEYS if s not in first)
    return list(first) + rest


def tpl_section_block(name):
    rows = TPL_KEYS.get(name.upper())
    if not rows:
        return "[%s]\n" % name
    out = ["[%s]" % name]
    for key, kind, note in rows:
        val = {"bool": "0", "int": "0", "float": "0",
               "str": '""', "raw": "0, 0, 0"}.get(kind, "")
        out.append("%s = %s   ; %s" % (key, val, note))
    return "\n".join(out) + "\n"

CATALOG = {
    "enemies": [
        ("ai_bird", "Harpy. An eagle that drops burning eggs. Flies, so it "
                    "needs an area object - [AI_PROP] area, default "
                    "'ai_area_bird'."),
        ("ai_satyr", "Satyr. Archer, and a surprisingly accurate one. Almost "
                     "always placed as ai_satyr_sniper (263 of 267 uses)."),
        ("ai_mino", "Minotaur. The standard bruiser, with an axe. Splits "
                    "into two smaller red minotaurs when killed - spawned by "
                    "the engine as ai_mino again, not a separate class."),
        ("ai_mino_gen2", "Blood minotaur. Smaller and weaker but more "
                         "berserk. Same class as ai_mino with the red flag "
                         "on; [AI_MINO] isRed = 1 is the other way to set "
                         "it."),
        ("ai_mino_atrium", "Minotaur, lev_1_5_atrium variant."),
        ("ai_rat", "Rat. Sprints at you and explodes."),
        ("ai_tiger", "Tiger. Fast, usually in groups. Circles you and leaps "
                     "when you are looking elsewhere."),
        ("ai_lion", "Lion. Same behaviour as the tiger - literally the same "
                    "class, aiTIGER, registered under a second name."),
        ("ai_croc", "Crocodile. Easy to avoid, painful if it reaches you."),
        ("ai_sketavr", "Skeleton centaur. Charges. NOTE THE SPELLING: the "
                       "CLASS is ai_sketavr, but the TEMPLATE the levels use "
                       "is ai_skeletavr - the engine compares that one "
                       "separately. See lev_2_5_coliseum."),
        ("ai_amur", "Amur. Small flying cupid that shoots arrows."),
        ("ai_cerber", "Cerberus. Two-headed dogs in packs. Vicious."),
        ("ai_glad_mace", "Mace gladiator. Throws flaming maces. _fat is the "
                         "heavy one, with or without a helmet."),
        ("ai_glad_knife", "Knife gladiator. Throws blue flaming knives. "
                          "_fat likewise."),
        ("ai_skel", "Skeleton. The base class; the levels always name a "
                    "weapon - ai_skel_sword, ai_skel_spear, "
                    "ai_skel_flexible. lev_2_4_cages has one typed "
                    "'ai_skel-spear' with a hyphen: the prefix still "
                    "resolves, so it spawns, but the _spear test misses and "
                    "it comes up with the default weapon."),
        ("ai_skel_sword", "Skeleton with a sword."),
        ("ai_skel_spear", "Skeleton with javelins."),
        ("ai_skel_flexible", "Skeleton, agile variant."),
        ("ai_skel_kamik", "Kamikaze skeleton. A shield-carrying skeleton "
                          "that charges and throws itself at you."),
        ("ai_cent", "Centaur. Living, not skeletal. Charges with a spear, "
                    "very fast and hard to hit."),
        ("ai_cyclop_mini", "Mini cyclops. Spits burning rocks at you, and "
                           "clubs you when you get close. Half scale and "
                           "explicitly not a boss. ai_cyclops_mini is the "
                           "same thing - both spellings ship."),
        ("ai_gefest_mini", "Mini Hephaestus. A half-scale smith that hurls "
                           "molten metal. An ordinary enemy - the boss flag "
                           "is only set when the name lacks _mini."),
        ("ai_atlas", "Atlas statue. _walk and _stairs are its variants."),
        ("ai_diskobolus", "Discobolus statue. Throws its discus. _walk "
                          "walks."),
        ("ai_perseus", "Perseus statue."),
        ("ai_sphinx", "Sphinx statue."),

        ("ai_cyclop", "BOSS. Cyclops - the full-size one, spitting burning "
                      "rocks and clubbing what gets close. NEEDS A SCRIPT: lev_2_5_coliseum places it "
                      "as a SNIA with tpl ai_cyclop and an [AI_PROP] "
                      "navArea naming a navigation volume."),
        ("ai_gefest", "BOSS. Hephaestus - slow, enormously durable. NEEDS A "
                      "SCRIPT. lev_4_3_hephaestus brings him with the "
                      "spawner group &dom_ai_gefest."),
        ("ai_medusa", "BOSS. Flying gargoyle. The one boss that needs no "
                      "special setup: lev_7_5_medusa places a plain SNIA "
                      "with [AI_MEDUSA] navHeight naming a height volume."),
        ("ai_zevs", "BOSS. Zeus, the final one. Thunderbolts, and summons "
                    "minions. NEEDS A SCRIPT: lev_10_4_zeus drives the whole "
                    "ending from his [ON_COMPLETE] chain. Spelled zevs, not "
                    "zeus."),
    ],
    "items": [
        ("item_medkit1", "+10 Health, also above 100, up to 200"),
        ("item_medkit2", "+25 Health, up to 100"),
        ("item_medkit", "+25 Health, up to 100 - same as item_medkit2"),
        ("item_medkit3", "+100 Health, up to 100"),
        ("item_medkit4", "+200 Health, up to 200"),
        ("item_armor1", "+10 Armor, up to 100"),
        ("item_armor2", "+25 Armor, up to 100"),
        ("item_armor3", "+100 Armor, up to 100"),
        ("item_armor4", "+200 Armor, up to 200"),
        ("item_key", "Level key - does NOTHING on its own. It needs an "
                     "[ON_COMPLETE] somewhere or it is useless."),
        ("item_money", "+10 Gold"),
        ("item_treasure_small", "+10 Gold - in Treasure Hunt multiplayer the "
                                "item_treasure_ pickups do not count gold, "
                                "they count how many treasures you collect"),
        ("item_treasure_helmet1", "+10 Gold"),
        ("item_treasure_helmet", "+20 Gold"),
        ("item_treasure_sword", "+30 Gold"),
        ("item_treasure_shield", "+40 Gold"),
        ("item_treasure_armor", "+50 Gold"),
        ("item_quad_damage", "Power-up: Titan Damage. Your weapons do 4 times the damage for 30 seconds. "
                             "It works in every mode: in single player and co-op walking into it buys it for 50 gold (with less it stays there), in Fragmatch and Treasure Hunt it is free and comes back after 75 seconds. You keep it until you press its key, and can hold one at a time. The altar button \"quad_damage\" sells the same thing"),
        ("item_unholy_armor", "Power-up: Immortality. Nothing hurts you for 30 seconds, except falls, drowning, death areas, blades and spikes. "
                              "It works in every mode: in single player and co-op walking into it buys it for 50 gold (with less it stays there), in Fragmatch and Treasure Hunt it is free and comes back after 75 seconds. You keep it until you press its key, and can hold one at a time. The altar button \"unholy_armor\" sells the same thing"),
        ("pwp_stg_item", "Shotgun item (+10 ammo) - the _item pickups unlock "
                         "the weapon slot; place one if your level has ammo "
                         "for that weapon"),
        ("pwp_mcg_item", "Machinegun item (+100)"),
        ("pwp_crb_item", "Crossbow item (+12)"),
        ("pwp_acd_item", "Acid gun item (+10)"),
        ("pwp_bsk_item", "Bazooka item (+8)"),
        ("pwp_mdg_item", "Medusa gun item (+10)"),
        ("pwp_mng_item", "Minigun item (+200)"),
        ("pwp_bmb_item", "Grenade item (+1)"),
        ("pwp_amg_item", "Atomic gun item (+8)"),
        ("pwp_stg_ammo", "Shotgun ammo +10"),
        ("pwp_mcg_ammo", "Machinegun ammo +50"),
        ("pwp_crb_ammo", "Crossbow ammo +6"),
        ("pwp_acd_ammo", "Acid ammo +5"),
        ("pwp_bsk_ammo", "Bazooka ammo +4"),
        ("pwp_mdg_ammo", "Medusa ammo +9"),
        ("pwp_mng_ammo", "Minigun ammo +100"),
        ("pwp_bmb_ammo", "Grenade ammo +1"),
        ("pwp_amg_ammo", "Atomic gun ammo. amg is the atomic gun's own code "
                         "(pwp_amg.tpl, pwp_amg_item.tpl); pwp_atm_ammo, which "
                         "four shipped SNIAs name, is a typo for this"),
    ],
    "classes": [
        ("item", "Any pickup - the TPL name selects which, and it does not "
                 "have to be a pickup model. class = item is the whole of "
                 "the behaviour: bob, spin, wait to be walked into, play the "
                 "pickup sound, vanish. The tpl is only what gets drawn "
                 "while it waits, so ai_mino or a door template works and "
                 "gives you a spinning minotaur you can collect. It will not "
                 "GRANT anything - the grant is keyed off the stock names in "
                 "the item table - but the engine raises no complaint and "
                 "puts it on screen quite happily."),
        ("door", "Door; template needs OPEN/CLOSE sequences"),
        ("button", "Lever; template needs PUSH/POP sequences"),
        ("dynamic", "Generic animated prop (lifts, gates, moving steps)"),
        ("cinema", "Cutscene; plays a slice of the level's camera path"),
        ("water", "Water surface"), ("lava", "Lava surface"),
        ("trampoline", "Launch pad, and it really does work in the class "
                       "field: put it there and whatever the tpl draws "
                       "becomes something that throws you when you step on "
                       "it. No shipped level places one that way, though - "
                       "all 132 are a SNIA with tpl = \"trampoline\" and the "
                       "class left EMPTY, which gets the stock pad model as "
                       "well as the behaviour. Either field works; only one "
                       "of the two also gives you a mesh."),
        ("sob_niche", "Breakable wall niche"),
        ("sob_tra_altar", "Trading altar"), ("sob_tra_button", "Altar rune button"),
        ("sob_tree", "Tree"), ("sob_grass", "Grass patch"),
        ("sob_geyser", "Geyser"), ("sob_spike", "Spike trap"),
        ("sob_katapult", "Catapult"),
        ("flare", "Light flare"), ("ripple", "Water ripple"),
        ("sfx_flame", "Torch/fire. Its template must have a node named FLAME*, "
                      "and the [FLAME] sheet's int keys need numbers, not Yes"),
        ("sob_blade", "Swinging blade trap. [SOB_BLADE] trackObj and killArea name the nodes of its model that move and kill"),
        ("barrel", "Breakable barrel that hurts what is near it. Its model needs the node geom_debris"),
        ("mirror", "Breakable mirror. Its model needs the node geom_debris"),
        ("tripod", "Breakable tripod with a flame. Its model needs the node geom_debris"),
        ("sfx_waterfall", "Waterfall foam, at the nodes named &h_&nc_area of its model (at most 9)"),
        ("sfx_water_stream", "Jet of water. Its model needs the node emitter; [WATER] height and size"),
        ("sfx_fountain", "Fountain. Its model needs the nodes &h_&nc_AreaTop, AreaMed, AreaBot and AreaDrops"),
        ("sfx_altar", "Lightning altar. Its model needs the nodes emitter_bottom and emitter_top; START and STOP"),
        ("sfx_portal", "Portal with flames and sparks. Its model needs the node emitter; START works once"),
        ("sfx_mirrors", "Light beam of the mirror puzzle in 5_3. Hidden until UNLOCK"),
        ("flame", "Yellow to red fire made of particles. Needs no model, gives no light, hurts nobody"),
        ("smoke", "Dark smoke, rises from the actor. Needs no model. [ANIM] emitTime and delayTime make it come in puffs"),
        ("steam", "White steam, rises from the actor. Needs no model. [ANIM] emitTime and delayTime as for smoke"),
        ("gas", "Small pale specks. Needs no model. [GEOM] object = a level object they rise from, every face of it"),
        ("spark", "Small sparks, again and again, the way the actor faces. Needs no model"),
        ("runway_light", "Light that jumps along a path. Make it with Actors > Running lights: its model must be a path, with any other model nothing appears. Always on"),
        ("wr_ui_cherep", "The menu skull (ui.lg). Finds the node named cherep* "
                         "and runs a hard-coded 4x4, 16-frame, 2 s looping "
                         "sprite-sheet animation on it; takes no properties"),
        ("ui_snd_woofer", "The menu's music/ambience driver (ui.lg)"),
    ],
    "commands": [
        ("UNLOCK", "Clear one lock. This is how a cinema, door or spawner is released."),
        ("LOCK", "Add a lock back."),
        ("ACTIVATE", "Turn on (domains, visibility cells)."),
        ("DEACTIVATE", "Turn off."),
        ("START", "Play an animation - pair with s1_name = the sequence."),
        ("STOP", "Stop an animation."),
        ("TOGGLE", "Flip state."),
        ("OPEN", "Open a door."), ("CLOSE", "Close a door."),
        ("SET", "Set a value - used with music: s1_tempo = soft|hard|fight."),
        ("SHOW", "Show a message - s1_id = a string-table id."),
        ("PICK", "Force-pick an item."),
        ("USE_KEY", "Consume a key."),
        ("CLEAN", "Clear/reset."),
    ],
    "singletons": [
        ("music", 'The music system, addressed 123 times in the shipped '
                  'levels and always the same way: cmd="SET" with the tempo '
                  'to switch to -- soft, hard or fight -- in s1_tempo (or '
                  's1_name; the slot is the same one, the label is free). '
                  'The named tracks themselves come from the level\'s global '
                  '[MUSIC] sheet, so this only picks which of the three is '
                  'playing. delay works.'),
        ("msg", 'The message HUD: THE way to put a line on screen from a '
                'trigger, and the answer to "how do I show a message from a '
                '&dom_act". 43 uses, all cmd="SHOW" with the string-table id '
                'in s1_id:\n'
                '    [ON_ACTIVATE]\n'
                '    objName = "msg"\n'
                '    cmd     = "SHOW"\n'
                '    s1_id   = "LIN_P_find_key"\n'
                '    delay   = 1\n'
                'Works in any command block -- a domain\'s '
                '[ON_ACTIVATE], a pickup\'s [ON_COMPLETE], a spawner\'s. '
                'f1_time overrides the 1.5-second display. Note this is the '
                'ID, not the text: an id the string table does not have '
                'shows nothing, exactly as with [DOM_MSG] msg. A &dom_msg '
                'domain is the other route, and that one fires on ENTRY '
                'rather than on a command.'),
    ],
    "sounds": [
        "object_flame", "object_gates_open", "object_gates_close",
        "object_lever", "object_grate_open", "object_cross_lift_loop",
        "sfx_footstep_appear", "bridge_crash_1", "bridge_crash_2",
    ],
    "engine_tpls": [
        ("trampoline", "Launch pad. [TRAMPOLINE] height = how high, target = "
                       "a SNIA to land on, randShift = scatter. 132 of them "
                       "ship, every one a classless SNIA."),
        ("barrel", "Explosive barrel. The commonest prop in the game (558)."),
        ("tripod", "Fire tripod / brazier."),
        ("vase", "Breakable vase. vase_light_1..3 and vase_dark_1..3 are the "
                 "lit and unlit variants."),
        ("vase_light_1", "Lit vase."), ("vase_light_2", "Lit vase."),
        ("vase_light_3", "Lit vase."),
        ("vase_dark_1", "Unlit vase."), ("vase_dark_2", "Unlit vase."),
        ("vase_dark_3", "Unlit vase."),
        ("mirror", "Mirror prop."),
        ("sfx_flame", "Torch flame. The second commonest thing in the game "
                      "(533). Also usable with class sfx_flame on a template "
                      "whose node is named FLAME*."),
        ("sfx_portal", "Teleport portal effect."),
        ("sfx_altar", "Altar effect."),
        ("sfx_fountain", "Fountain effect."),
        ("sfx_water_stream", "Falling water effect."),
    ],

    "distrib": [
        ("even", "Spread evenly across the domain"),
        ("formation", "Spawn in a group formation"),
        ("distant", "Spawn as far from the player as the domain allows"),
    ],
}


PATTERNS = {


"Boss / Cyclops (lev_2_5_coliseum)": (
'''[AI_PROP]
isPlrNoVisibility=1
navArea = "navigation_area_cyclop"

[ON_COMPLETE]
objName = "Actor_niche"
cmd = "UNLOCK"
delay = 5

[ON_COMPLETE_1]
objName = "msg"
cmd = "SHOW"
s1_id = "LIN_W_real_battle"
delay = 3

[ON_COMPLETE_2]
objName = "&dom_kill_1"
cmd = "UNLOCK"
delay = 2''',
 "On a SNIA with tpl=\"ai_cyclop\". navArea NAMES A MESH the cyclops is "
 "allowed to walk in - without it he has nowhere to go. isPlrNoVisibility "
 "keeps him from reacting until the fight starts. This is the shipped "
 "lev_2_5_coliseum script."),

"Boss / Zeus (lev_10_4_zeus)": (
'''[IACTIVE]
nmbLocks=1

[ON_UNLOCK]
objName = "music"
cmd = "SET"
s1_tempo = "fight"
delay = 1

[ON_COMPLETE]
objName="Actor_Throne"
cmd="START"
s1_name="TURN_2"
delay=2.5

[ON_COMPLETE_1]
objName = "&dom_tpt_end_game"
cmd = "UNLOCK"
delay=18

[ON_COMPLETE_2]
objName = "music"
cmd = "SET"
s1_tempo = "soft"
delay = 1

[ON_COMPLETE_3]
objName = "&dom_kill"
cmd = "UNLOCK"
delay=1

[ON_COMPLETE_4]
objName="Actor_cinematic_2"
cmd="UNLOCK"''',
 "On a SNIA with tpl=\"ai_zevs\" (zevs, not zeus). He starts LOCKED, so "
 "something has to UNLOCK him - that is what starts the fight and the "
 "music. His death then drives the whole ending. The shipped script."),

"Boss / Medusa (lev_7_5_medusa)": (
'''[IACTIVE]
nmbLocks=1

[AI_MEDUSA]
navHeight = "poly_height_inner"

[ON_COMPLETE]
objName="&dom_kill"
cmd="UNLOCK"
delay=5''',
 "On a SNIA with tpl=\"ai_medusa\". The easy one: she flies, so navHeight "
 "names a mesh that sets her flying height, and that is all the setup "
 "there is. Drop the [IACTIVE] block and she is live from level start."),

"Boss / Hephaestus (ai_gefest)": (
'''[IACTIVE]
nmbLocks=1

[AI_PROP]
navArea = "navigation_area_gefest"

[ON_COMPLETE]
objName="&dom_tpt_exit"
cmd="UNLOCK"
delay=3''',
 "On a SNIA with tpl=\"ai_gefest\". RECONSTRUCTED, not shipped: no level "
 "in the set actually places one. lev_4_3_hephaestus and lev_7_4_city both "
 "UNLOCK a \"&dom_ai_gefest\" that is not in the file, so what they had "
 "is missing. This follows the cyclops pattern, which is the closest "
 "relative - aiGEFEST_GENERIC and aiCYCLOP set the same boss flag the same "
 "way."),

"AI / Simple ambush (one wave)": (
'''[DOMAIN]
height = 16

[AI_SPAWN]
oppClass="ai_skel_sword"
nSpawn=6
nSpawnFirst=3
nMaxSimultSame=4
timeOppSpawn=1
nKillComplete=6''',
 "Walk in, six skeletons arrive three at a time. Put this on a &dom_ai mesh. "
 "nKillComplete = nSpawn means the encounter completes when they are all dead."),

"AI / Locked arena, unlock the exit when cleared": (
'''[DOMAIN]
height = 24

[IACTIVE]
nmbLocks=1

[AI_SPAWN]
oppClass="ai_mino"
nSpawn=25
nSpawnFirst=8
nMaxSimultSame=8
timeOppSpawn=1
nKillComplete=25
distrib="even"

[ON_COMPLETE]
objName="&dom_tpt_exit"
cmd="UNLOCK"
delay=2

[ON_COMPLETE_1]
objName="music"
cmd="SET"
s1_tempo="soft"
delay=3''',
 "The classic gated fight: the room starts locked (nmbLocks=1) so something "
 "else must UNLOCK it, then 25 minotaurs spawn and clearing them opens the exit "
 "and drops the music back to calm."),

"AI / Two enemy types, staged": (
'''[DOMAIN]
height = 20

[AI_SPAWN]
oppClass="ai_skel_spear"
nSpawn=10
nMaxSimultSame=5
timeOppSpawn=.5
nKillComplete=10

[ON_COMPLETE]
objName="&dom_ai_wave2"
cmd="UNLOCK"
delay=1

[ON_COMPLETE_1]
objName="msg"
cmd="SHOW"
s1_id="LIN_W_message_id"
delay=1.5''',
 "Wave one. Make a second &dom_ai volume named &dom_ai_wave2 with "
 "[IACTIVE] nmbLocks=1 and its own [AI_SPAWN]; this one unlocks it."),

"AI / Snipers on a ledge (statues that wake up)": (
'''[DOMAIN]
height = 16

[IACTIVE]
nmbLocks=1

[AI_SPAWN]
oppClass="ai_satyr_sniper"
nSpawn=4
nSpawnFirst=4
timeOppSpawn=.1
nKillComplete=4
distrib="distant"

[AI_PROP]
isSniper=1
isStatue=Yes
isNoSFXAppear=1''',
 "Four archers that stand as statues until the domain is unlocked, then spawn "
 "at the far edge and shoot from range."),

"AI / Enemies confined to an area": (
'''[DOMAIN]
height = 20

[AI_SPAWN]
oppClass="ai_tiger"
nSpawn=3
nMaxSimultSame=3
timeOppSpawn=2
nKillComplete=3

[AI_PROP]
navArea="&dom_tiger_area"
navBanCross="&dom_tiger_BANarea"''',
 "Keeps the spawned enemies inside one volume. Make two more &dom meshes named "
 "to match: the area they may walk in, and one they must not cross."),

"AI / Arena waves (STAGE blocks)": (
'''[DOMAIN]
height = 32

[IACTIVE]
nmbLocks=1

[STAGE_1]
y=0
objMarkup="arena_markup_1"

[STAGE_2]
y=0
objMarkup="arena_markup_2"

[STAGE_3]
y=0
objMarkup="arena_markup_3"

[ON_COMPLETE]
objName="&dom_tpt_exit"
cmd="UNLOCK"''',
 "A &dom_arena volume. Each STAGE names a markup object holding that wave's "
 "spawn points. Up to STAGE_5."),

"Teleport / Within the level (to an anchor)": (
'''[TELEPORT]
anchor="DEST_ANCHOR"

[DOMAIN]
height = 16''',
 "Walk in, come out at the SNIA named DEST_ANCHOR. Add a SNIA with that exact "
 "name where the player should arrive."),

"Teleport / Locked until something unlocks it": (
'''[IACTIVE]
nmbLocks=1

[TELEPORT]
anchor="DEST_ANCHOR"
isDelayed=1

[DOMAIN]
height=28''',
 "Same, but nothing happens until an ON_COMPLETE somewhere sends UNLOCK here. "
 "isDelayed fades the screen before moving."),

"Teleport / Level exit (load another scene)": (
'''[TELEPORT]
sceneName="lev_1_3_rotunda"
anchor="Actor_anchor_zal_rotunda"

[DOMAIN]
height = 16''',
 "Loads another .lg and places the player at that level's named anchor. "
 "sceneName can also be a path like ..\\\\scenes\\\\lev_1_4_corridors.lg"),

"Teleport / Level exit, locked, completes the level": (
'''[IACTIVE]
nmbLocks=1

[TELEPORT]
sceneName="lev_1_1_outdoor"
isLevelComplete=Yes

[DOMAIN]
height = 16''',
 "The end-of-level portal: stays shut until the level's objective unlocks it."),

"Trigger / Plain 'player walked in' action": (
'''[DOMAIN]
height = 16

[DOM_ACTION]
isActive=Yes
isActOnce=Yes

[ON_ACTIVATE]
objName="TARGET"
cmd="UNLOCK"''',
 "The general-purpose trigger volume. isActOnce=Yes fires once and stops."),

"Trigger / Show a message once": (
'''[DOMAIN]
height = 16

[DOM_ACTION]
isActive=Yes
isActOnce=Yes

[ON_ACTIVATE]
objName="msg"
cmd="SHOW"
s1_id="LIN_W_message_id"
delay=0.5''',
 "'msg' is an engine-side singleton - you don't create it. s1_id is a "
 "string-table id."),

"Trigger / Switch the music": (
'''[DOMAIN]
height = 16

[DOM_ACTION]
isActive=Yes
isActOnce=Yes

[ON_ACTIVATE]
objName="music"
cmd="SET"
s1_tempo="fight"
delay=0''',
 "'music' is an engine-side singleton. s1_tempo is soft, hard or fight - it "
 "picks which track from the level's [MUSIC] set to switch to."),

"Trigger / Fire several targets at once": (
'''[DOMAIN]
height = 16

[DOM_ACTION]
isActive=Yes
isActOnce=Yes

[ON_ACTIVATE]
objName="Actor_door_01"
objName_1="Actor_door_02"
objName_2="&dom_ai_room"
cmd="UNLOCK"

[ON_ACTIVATE_1]
objName="music"
cmd="SET"
s1_tempo="hard"
delay=1''',
 "objName_1..objName_8 send the SAME cmd to more targets. A numbered "
 "[ON_ACTIVATE_1] block sends a DIFFERENT command."),

"Door / Auto-opening, with sounds": (
'''[DOOR]
nmbLocks=0
isOpenOnce=0
radOpen=10

[SOUND_CHN]
minDist = 20
maxDist = 60

[SOUND]
name = "object_gates_open"
isInfLoop = 0
isSkipSame = 1
animSeq = "OPEN"

[SOUND_1]
name = "object_gates_close"
isInfLoop = 0
isSkipSame = 1
animSeq = "CLOSE"''',
 "Opens when the player gets within radOpen. The door's template must have "
 "OPEN and CLOSE sequences or it will not initialise."),

"Door / Locked, needs a key": (
'''[DOOR]
nmbLocks=1
isOpenOnce=1
isOpenForever=1
radOpen=8''',
 "Needs one UNLOCK (from an item_key pickup or a script) before it will open, "
 "then stays open."),

"Button / Lever that unlocks things": (
'''[BUTTON]
isPushOnce=1

[ON_ACTIVATE]
objName="Actor_door_01"
objName_1="Actor_door_02"
cmd="UNLOCK"

[ON_ACTIVATE_1]
objName="&dom_ai_ambush"
cmd="UNLOCK"
delay=1.5

[SOUND_CHN]
minDist = 20
maxDist = 60

[SOUND]
name = "object_lever"
isInfLoop = 1
isSkipSame = 1
animSeq = "PUSH"''',
 "A one-shot lever. Its template needs PUSH and POP sequences."),

"Dynamic / Lift or gate, triggered": (
'''[DYNAMIC]
isStartAnim=No
isCycleAnim=No

[SOUND_CHN]
minDist = 50
maxDist = 200

[SOUND]
name = "object_cross_lift_loop"
isInfLoop = 1
isSkipSame = 0
animSeq = "MOVE"''',
 "Holds frame 0 until something sends START with s1_name = the sequence. "
 "Put this on the dynamic actor itself."),

"Dynamic / Trigger for a moving object": (
'''[DOMAIN]
height = 100

[DOM_ACTION]
isActive=Yes
isActOnce=Yes

[ON_ACTIVATE]
objName="Actor_mover_1"
cmd="START"
s1_name="MOVE"''',
 "START needs s1_name naming a sequence in the target's template. Add "
 "b1_isLoop=Yes to keep it cycling."),

"Dynamic / Do something at a specific animation frame": (
'''[DYNAMIC]
nmbLocks=0
isStartAnim=No
isCycleAnim=No

[ON_ACTION_FRAME_"PUSH_UP"_1]
objName="&dom_action_step_01"
cmd="LOCK"

[ON_ACTION_FRAME_"PUSH_UP"_2]
objName="Actor_broken_step_01"
cmd="UNLOCK"

[SOUND_CHN]
minDist = 25
maxDist = 100

[SOUND]
name = "sfx_footstep_appear"
isInfLoop = 0
isSkipSame = 0
animSeq="MOVE_UP"
actionFrame=0''',
 "Fires commands partway through an animation. The sequence name must be in "
 "quotes inside the section name, exactly as shown."),

"Cinema / Cutscene trigger": (
'''[DOMAIN]
height = 100

[DOM_ACTION]
isActive=Yes
isActOnce=Yes

[ON_ACTIVATE]
objName="Actor_cinematic_1"
cmd="UNLOCK"''',
 "A cinema is released with UNLOCK, not START - its template carries "
 "[CINEMA] nmbLocks=1 and sits locked until something clears it."),

"Cinema / Template sheet with a mid-shot command": (
'''[CINEMA]
nmbLocks = 1

[FRAME_1]
fade_FrameLen = 0
fade_IsOut = Yes
command_objName = "Actor_vorota_7"
command_cmd = "OPEN"
command_b1_isSkipAnim = Yes

[FRAME_2]
fade_FrameLen = 5
fade_IsOut = No

[FRAME_87]
fade_FrameLen = 2
fade_IsOut = Yes''',
 "Goes on the cinema TEMPLATE. The FRAME_n numbers must fall inside the "
 "sequence's own frame range. A command block on the first frame is how a "
 "cutscene opens the gate it is showing you."),

"Item / Pickup that unlocks a fight": (
'''[ON_COMPLETE]
objName="&dom_ai_mino"
objName_1="&dom_ai_bird"
cmd="UNLOCK"
delay=0

[ON_COMPLETE_1]
objName="music"
cmd="SET"
s1_tempo="fight"
delay=1

[ON_COMPLETE_2]
objName="msg"
cmd="SHOW"
s1_id="LIN_W_get_weapon"
delay=0.3''',
 "Goes on the item SNIA. Taking the weapon springs the ambush."),

"Item / Locked pickup (needs keys)": (
'''[IACTIVE]
nmbLocks=2

[ON_COMPLETE]
objName="&dom_tpt_finish"
cmd="UNLOCK"
delay=5.0''',
 "Two UNLOCKs must reach this item before it can be picked up."),

"Item / Placement tuning": (
'''[ITEM]
isPlaceGround=Yes
isRotated=Yes
height=0.95
heightDisp=0.6
nmbPicks=1''',
 "The classic bob-and-spin pickup. isRotated=No and isPlaceGround=No for "
 "something mounted on a wall."),

"Prop / Destructible (barrel, vase)": (
'''[DESTROY]
isPlaceGround=No
damage=40''',
 "Blows up when shot and deals `damage` around it."),

"Prop / Torch flame": (
'''[FLAME]
isDayNight=1
isLight=1
size=1
isStartSFX=Yes
lightDistOff=INF

[SOUND_CHN]
minDist = 4
maxDist = 11

[SOUND]
name = "object_flame"
isInfLoop = 1
isSkipSame = 1
isStartPlay = 1''',
 "A burning torch with its looping crackle. isDayNight and isLight are read "
 "with GetInt, so they must be NUMBERS -- `Yes` or `No` there parse as "
 "nothing and the engine treats the key as absent. isDayNight is the gate: "
 "without it there are no sparks, no smoke, and `size` and `isStartSFX` are "
 "never read. The template also needs a node named FLAME*."),

"Prop / Breakable niche": (
'''[IACTIVE]
nmbLocks = 1

[NICHE]
distFromEdge = 0
nPiece=15''',
 "A wall section that shatters into nPiece fragments once unlocked."),

"Prop / Trampoline to a target": (
'''[TRAMPOLINE]
target = "trg_ramp_1"
height = 10''',
 "Arcs whoever steps on it toward the named SNIA. Drop `target` and set "
 "speedXZ instead to throw along the trampoline's facing."),

"World / Visibility cell": (
'''[DOM_VIS]
vis="&dom_vis_02"
vis_1="&dom_vis_03"
vis_2="&dom_vis_07"''',
 "Goes on a &dom_vis volume and lists the other cells visible from inside it. "
 "This is the level's occlusion system - the single most common domain type in "
 "the shipped levels."),

"World / Kill volume (lava, pit)": (
'''[DOMAIN]
height = 8

[DOM_KILL]
isNoPlr=0''',
 "Kills anything that enters. isNoPlr=1 spares the player."),

"World / Ambient sound region": (
'''[DOMAIN]
height = 20

[DOM_SND]
fadeTime = 1

[SOUND_CHN]
minDist = 20
maxDist = 60
isDisable3D = Yes

[SOUND]
name = "object_flame"
isInfLoop = 1
isSkipSame = 1
isStartPlay = 1''',
 "A &dom_snd volume that fades a looping ambience in and out."),

"World / Water surface": (
'''[WATER]
maxAmp=1
freqXZ=1
freqTime=0.15
maxDistUpdate=60.0
maxAmpUV=0.1
freqXZUV=1
freqTimeUV=0.15
scrollUSpeedBase=-0.05
scrollVSpeedBase=0.25

[REFLECTION]''',
 "Goes on the water MESH itself. maxAmp=0 makes it flat. [REFLECTION] just "
 "has to be present to enable planar reflection."),

"World / Lava surface with fireballs": (
'''[WATER]
maxAmp=2
freqXZ=1
freqTime=0.15
maxDistUpdate=60.0

[LAVA]
nameEmitter="Lava_emitter&dom"
speedY=30
speedYDisp=3
speedXZ=1
count=3
countDisp=1
time=3

[FOG]
isGround = Yes
color = 213, 69, 10
depth = 15
nearIntensity = 0.1
farIntensity = 0.8
farDist = 35''',
 "Lava needs three things: the surface waves, the blob emitter naming a "
 "sub-object, and usually a separate &dom_kill volume over it to hurt the "
 "player."),

"World / Mirror surface": (
'''[MIRROR]
isMirror=1
color=200,200,200
priority=1
isClipping=1''',
 "Turns a flat mesh into a mirror."),

"Scene / Music set": (
'''[MUSIC]
soft = "Indoor_Soft"
hard = "Indoor_Hard"
fight = "Indoor_Fight"
cur = "hard"''',
 "The level's global sheet. Only City, Greek and Indoor have all three tracks; "
 "see the Music presets in Scene properties for the families that don't."),
}


def patterns_by_group():
    out = {}
    for key, (script, help_) in PATTERNS.items():
        grp, _, nm = key.partition(" / ")
        out.setdefault(grp, []).append((nm or key, script, help_))
    return out


def _wrap_para(name, desc, width=71, col=28):
    import textwrap
    out = []
    first = True
    for para in str(desc).split("\n"):
        if para.strip() and para[:4] == "    ":
            if first:
                out.append("  " + name)
                first = False
            out.append(" " * (col + 2) + para[4:].rstrip())
            continue
        body = textwrap.wrap(para, max(20, width - col)) or [""]
        for ln in body:
            if first:
                out.append("  %-*s%s" % (col - 2, name, ln))
                first = False
            else:
                out.append(" " * col + ln)
    return out or ["  " + name]


def _wrap_entry(name, desc, width=71, col=28):
    import textwrap
    body = textwrap.wrap(desc, max(20, width - col)) or [""]
    out = ["  %-*s%s" % (col - 2, name, body[0])]
    out += [" " * col + ln for ln in body[1:]]
    return out


def reference_lines():
    L = []
    L.append("WILL ROCK SCRIPTING REFERENCE")
    L.append("Read out of the shipped levels; counts are real occurrences.")
    L.append("")
    L.append("=" * 72)
    L.append("SECTIONS")
    L.append("=" * 72)
    for name in sorted(SECTIONS):
        purpose, keys, where = SECTIONS[name]
        L.append("")
        L.append("[%s]   -- on %s" % (name, where))
        L.append("    %s" % purpose)
        for k in sorted(keys):
            L.append("      %-26s %s" % (k, keys[k]))
    L.append("")
    L.append("=" * 72)
    L.append("ENEMY CLASSES  (oppClass in [AI_SPAWN], or a SNIA nameClass)")
    L.append("=" * 72)
    for n, d in CATALOG["enemies"]:
        L.extend(_wrap_entry(n, d))
    L.append("")
    L.append("=" * 72)
    L.append("ITEM / PICKUP TPLs  (the SNIA's tpl field; class is always 'item')")
    L.append("=" * 72)
    L.append("  A pickup is an ANCHOR - a SNIA and nothing else. The engine")
    L.append("  supplies the mesh from the tpl name, so it needs no LPTA")
    L.append("  template in the level and giving it one is wrong.")
    L.append("")
    for n, d in CATALOG["items"]:
        L.extend(_wrap_entry(n, d))
    L.append("")
    L.append("=" * 72)
    L.append("SNIA CLASSES")
    L.append("=" * 72)
    for n, d in CATALOG["classes"]:
        L.extend(_wrap_entry(n, d))
    L.append("")
    L.append("=" * 72)
    L.append("THE ENGINE'S OWN TEMPLATES  (tpl = ..., class LEFT EMPTY)")
    L.append("=" * 72)
    L.append("  These need no LPTA template in the level. The engine supplies")
    L.append("  the mesh and the behaviour from the name alone, and the class")
    L.append("  field stays blank - which is why 'trampoline' is a TPL, not a")
    L.append("  class, in all 132 of its shipped placements.")
    L.append("")
    for n, d in CATALOG["engine_tpls"]:
        L.extend(_wrap_entry(n, d))
    L.append("")
    L.append("=" * 72)
    L.append("COMMANDS  (cmd = ...)")
    L.append("=" * 72)
    for n, d in CATALOG["commands"]:
        L.extend(_wrap_entry(n, d))
    L.append("")
    L.append("  Engine-side objects any script can address by name. They are")
    L.append("  not objects in the level -- nothing is called 'msg' or")
    L.append("  'music' in any shipped .lg -- so Check script references")
    L.append("  does not flag them, and you do not place anything for them:")
    L.append("")
    for n, d in CATALOG["singletons"]:
        L.extend(_wrap_para(n, d))
        L.append("")
    L.append("")
    L.append("=" * 72)
    L.append("SPAWN DISTRIBUTION  (distrib = ...)")
    L.append("=" * 72)
    for n, d in CATALOG["distrib"]:
        L.append("  %-26s %s" % (n, d))
    L.append("")
    L.append("=" * 72)
    L.append("HOW THE PIECES CONNECT")
    L.append("=" * 72)
    L.append("""
  Everything is wired BY NAME. A script says objName="X" and the engine looks
  up an object, SNIA or actor called X at load time. A name that doesn't
  resolve is not a warning in-game -- for several classes it is a crash. Use
  Tools > Check script references to find those before you play.

  Locks are the sequencing mechanism. Give something [IACTIVE] nmbLocks=N and
  it ignores everything until N UNLOCK commands have reached it. That is how
  the shipped levels gate arenas behind keys, exits behind arenas, and
  cutscenes behind buttons -- there is no other flow-control construct.

  The event blocks differ only in WHEN they fire:
     ON_ACTIVATE    the player entered / pushed / opened this
     ON_DEACTIVATE  ... and then left
     ON_COMPLETE    this finished: every enemy dead, the item taken
     ON_UNLOCK      this object's last lock was just cleared
     ON_START       at level load
  Add _1, _2 ... for more blocks; add objName_1, objName_2 ... inside a block to
  send the SAME command to more targets.
  Neither has a limit, but both stop at the first gap: objName_4 is never
  read without objName_3, and the game stops reading ON_ blocks at the first
  number that no ON_ block of ANY kind uses ([ON_COMPLETE_3] is dropped if
  there is no ON_COMPLETE_2, ON_ACTIVATE_2, ... at all).
  Copy +1 (Ctrl+D in a script box) copies the block or numbered line under
  the cursor with the next free number: [ON_COMPLETE_1] -> [ON_COMPLETE_2],
  objName_3 -> objName_4, vis_2 -> vis_3, subDom1 -> subDom2, STAGE_1 -> STAGE_2.

  Typos the game silently ignores, found in the shipped levels: heigt
  (5_2) and heught (9_4) for height - those domains end up flat; s_1Name
  (6_1) for s1_Name; [AI_PROPS] for [AI_PROP]; s1_anim (2_5) is read by nothing.

  Domains are named, not typed. A mesh called "&dom_ai_room" is a spawner
  because of the "_dom_ai" substring in its name; "&dom_vis_04" is a
  visibility cell; "&dom_tpt_end" is a teleport. The [SECTION] you attach has
  to match the name, or nothing claims the volume.
""")
    return L


TPL_SCRIPT_TEMPLATES["Cutscene - fades and a mid-shot command"] = PATTERNS["Cinema / Template sheet with a mid-shot command"][0]
TPL_SCRIPT_TEMPLATES["Blade - spins, kills in its deadly frames"] = "[SOB_BLADE]\r\nisForwAxisX = Yes\r\n"
TPL_SCRIPT_TEMPLATES["Lift - waits for START"] = "[DYNAMIC]\r\nisStartAnim = No\r\nisCycleAnim = No\r\n"
