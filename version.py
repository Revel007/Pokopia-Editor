"""App version, read by the window (update check, What's New) and by PokopiaEditor.spec (exe file version).

Bump this before building a release; the GitHub release tag should be v<VERSION>.
Rewrite WHATS_NEW for each release, with only that version's changes: it is shown once, the first time that version is
opened. A test keeps older versions out.
WHATS_NEW_PAGE is the page its button opens (None for no button)."""
VERSION = (1, 18, 2)
VERSION_STR = '.'.join(map(str, VERSION))

WHATS_NEW = [
    ('1.18.2: Dye more items', '32 more accessories (necktie, ribbon, crown…) and 112 more blocks can be dyed in the bag, as in the game'),
    ('1.18.2: Blocks without paint', 'Island Map > Blocks: 63 blocks the game never paints, like the gold wall, no longer take a colour'),
    ('1.18.2: Recompia launcher', 'Its editor can dye the same items'),
]
WHATS_NEW_PAGE = 'Island Map'
