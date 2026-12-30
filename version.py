"""App version, read by the window (update check, What's New) and by PokopiaEditor.spec (exe file version).

Bump this before building a release; the GitHub release tag should be v<VERSION>.
Rewrite WHATS_NEW for each release: it is shown once, the first time that version is opened.
WHATS_NEW_PAGE is the page its button opens (None for no button)."""
VERSION = (1, 18, 2)
VERSION_STR = '.'.join(map(str, VERSION))

WHATS_NEW = [
    ('1.18.2: Dye more items', '32 more accessories (necktie, ribbon, crown…) and 112 more blocks can be dyed in the bag, as in the game'),
    ('1.18.2: Blocks without paint', 'Island Map > Blocks: 63 blocks the game never paints, like the gold wall, no longer take a colour'),
    ('1.18.2: Recompia launcher', 'Its editor can dye the same items'),
    ('1.18.1: Copies are solid', 'Copied house steps and other building parts are solid in the game again · Island > Repair fixes copies you already made'),
    ('1.18.1: Steps for houses', 'Houses placed from Items get the step at their door · it needs a free spot in front of the door'),
    ('1.18.1: Recompia launcher', 'Its editor has Choose a home on the Residents page too'),
    ('1.18.0: Choose a home', 'Residents: give anyone an empty habitat on any island · this also brings back residents missing from the game'),
    ('1.18.0: Moves to other islands', 'Residents moved to an island they had never been on show up there now · before, they vanished'),
    ('1.17.0: Habitats that count', 'Habitats you make or paste on the Island Map now count in the game too: walk up to them once · '
                                    'fires burn, lamps are on and meals are on the table'),
    ('1.17.0: Recompia launcher', 'The editor inside the Recompia launcher has its own pages now, with a smooth 3D map'),
    ('1.17.0: Changes list', 'The list before saving names residents who moved'),
    ('1.16.0: Co-op worlds', 'Open lists your co-op worlds · pick a player at the top to edit their name, bag and coins · '
                                    'stop the co-op server first'),
    ('1.15.0: More languages', 'The editor in 11 languages, most with the game\'s own names · '
                               'pick yours with the globe button at the top'),
    ('1.15.0: Item colours', 'Island Map > Items (was Place): a 3D preview and a colour for every part · '
                             'Repaint only recolours items already on the map'),
    ('1.15.0: Exact area', 'Shift-drag a box in Select, then type its X, Y and Z or drag its handles, in 2D and 3D'),
    ('1.15.0: Clean up in 3D', 'Blueprints, right-click, Clean up: click or drag to take parts away, right-click to put them back'),
    ('1.15.0: More game models', '1,459 of the 1,466 items you can place show their 3D model (they are built once more, about 30 seconds)'),
    ('1.15.0: Items told apart', 'Items with the same name say how they differ: colour, what they grow into · Paint is now called Blocks'),
    ('1.15.0: Mods on a Switch 2', 'The SD card layout is now for kaiHEN and ns2jb-modloader (untested on a console); '
                                   'the old one was for Atmosphère, which a Switch 2 cannot run'),
    ('1.14.2: Resident Battle Stadium', 'New experimental mod (game 3.0.0): battles with your residents at the Pokémon Center counter (Y) · '
                                        'install it on the Mods page, then tick it in the game\'s Add-Ons'),
    ('1.14.1: Unlimited Storage Range', 'The crafting mod has a new name and does more: cooking and the 3D printer use all your storage too · '
                                        'press Update on the Mods page, then tick the new name in the game\'s Add-Ons'),
    ('1.14.1: Play as Pokemon 1.9.10', 'Emulator and SD card: ZR now starts your Pokémon\'s ability every time · press Update on the Mods page'),
    ('1.14.1: More emulators found', 'Saves and mod folders of Eglantine, EmuDeck and other Eden or Yuzu forks are found on their own'),
    ('1.14.0: Power and Pokémon Centers', 'Power poles and transmitters you place or move on the Island Map are wired and '
                                          'get power · a moved Pokémon Center works (its map icon stays where it first stood)'),
    ('1.14.0: Camera in every tool', '3D: middle drag turns the camera in any tool · Shift + middle drag or right drag moves it'),
    ('1.14.0: Paint walls', '3D Paint blocks (and Repaint) work on walls and cliff sides too: the brush lies flat on the side you click'),
    ('1.14.0: Blueprint Clean up', 'Right-click a blueprint, Clean up: take away the parts the copy took by mistake, '
                                   'then save it or save it as a new one'),
    ('1.14.0: Replace in one sub area', 'Replace blocks asks which sub area (or all) and shows how many blocks change in each'),
    ('1.14.0: Quest items hidden', 'Items hides kits and markers a quest uses once · tick Show quest-only items to see them'),
]
WHATS_NEW_PAGE = 'Island Map'
