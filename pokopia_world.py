"""Recompia co-op worlds: each player's own name, bag and Life Coins.

A co-op world is a folder of the launcher (%LOCALAPPDATA%\\org.pkp-recomp.launcher\\world-servers\\<world>):
  account\\<id>\\G00\\...        the world's save: islands, residents, quests and all other progress, shared by everybody
  world-server\\players.txt     one line per player: name, look, position, bag, coins (its own copy; the save's bag is empty)
  world-server\\player-data.txt ability points (not edited here, only backed up with the rest)
The server reads the players from players.txt and never from the save, so an edit of the save's name, bag or coins does
nothing. Format: Recompia's runtime/games/pkp/world/server/pkp_world_records.cpp, checked on a real world (2026-12-26).
"""
import datetime
import os
import re
import shutil

PLAYERS, SERVER_DIR = 'players.txt', 'world-server'
KEPT = (PLAYERS, 'player-data.txt')         # what a backup of a world needs besides the save itself
OLD_BAG = 'v2-bag.bin'                      # a world made from a save of the first online co-op: its owner's bag
HEAD = 'recompia-world-players '
FIELDS = {2: 11, 3: 12, 4: 13}              # format: tab-separated fields; the name is always the last one
F_SEEN, F_COINS, F_BAG, F_CHOSEN = 7, 8, 9, 10
BAG_BYTES = 130 * 5                         # u32 item word + u8 count: the same bytes as the bag in the save
COINS_LIMIT = 0x7FFFFFFF
NAME_BYTES = 24


class Player:
    def __init__(self, line_no, fields):
        self.line_no, self.fields = line_no, fields
        self.uuid, self.name = fields[0], fields[-1]
        try:
            self.seen = datetime.datetime.fromtimestamp(int(fields[F_SEEN]))
        except (ValueError, OSError, OverflowError):
            self.seen = None
        self.coins, self.bag = 0, None      # bag None: no bag yet (it comes at the first join), or one we cannot read
        self.no_bag_yet = fields[F_COINS] == fields[F_BAG] == '-'
        try:
            coins, bag = int(fields[F_COINS]), bytes.fromhex(fields[F_BAG])
        except ValueError:
            return
        if 0 <= coins <= COINS_LIMIT and len(bag) == BAG_BYTES:
            self.coins, self.bag = coins, bag

    @property
    def stacks(self):
        return sum(1 for k in range(0, BAG_BYTES, 5) if self.bag[k + 4]) if self.bag else 0

    @property
    def short_name(self):
        """The name as far as the save's own name field holds it."""
        return self.name.encode('utf-8')[:NAME_BYTES].decode('utf-8', 'ignore')


class World:
    """The players of the co-op world a save folder belongs to."""

    def __init__(self, server_dir, name, root=None):
        self.dir, self.name = server_dir, name
        self.root = root                    # the world's folder; None for a backup made by the editor
        self.path = os.path.join(server_dir, PLAYERS)
        self.players, self.original, self.problem = [], None, ''
        try:
            with open(self.path, 'rb') as f:
                self.original = f.read()
        except FileNotFoundError:
            # never started: the server takes the character out of the save at the first start, so the save is what counts
            if os.path.isfile(os.path.join(server_dir, OLD_BAG)):
                self.problem = 'Start this world once in Recompia, then edit names, bags and coins here'
            return
        self._parse()
        if not self.players and not self.problem:
            self.problem = 'Nobody has joined this world yet: join it once, then edit names, bags and coins here'

    @classmethod
    def find(cls, folder):
        """The world of a save folder (the one with G00), or None for a single-player save."""
        folder = os.path.abspath(folder)
        inside = os.path.join(folder, SERVER_DIR)
        if os.path.isfile(os.path.join(inside, PLAYERS)):       # a backup: the players lie in the save's own folder
            m = re.search(r'\d{8}_\d{6}_(.+)$', os.path.basename(folder))
            return cls(inside, m.group(1) if m else os.path.basename(folder))
        account = os.path.dirname(folder)
        root = os.path.dirname(account)
        if os.path.basename(account).lower() != 'account':
            return None
        server = os.path.join(root, SERVER_DIR)
        if os.path.isdir(server) or os.path.isfile(os.path.join(root, 'server.toml')):
            return cls(server, os.path.basename(root), root)
        return None

    @property
    def started(self):
        return self.original is not None

    def _parse(self):
        other = 'This world is from another Recompia version: names, bags and coins cannot be edited'
        try:
            lines = self.original.decode('utf-8').split('\n')
        except UnicodeDecodeError:
            self.problem = other
            return
        head = lines[0].rstrip('\r')
        self.version = int(head[len(HEAD):]) if head.startswith(HEAD) and head[len(HEAD):].isdigit() else 0
        if self.version not in FIELDS:
            self.problem = other
            return
        for n, line in enumerate(lines[1:], 1):
            f = line.rstrip('\r').split('\t', FIELDS[self.version] - 1)
            if len(f) == FIELDS[self.version] and re.fullmatch('[0-9a-f]{32}', f[0]):   # others stay as they are
                self.players.append(Player(n, f))
        self.players.sort(key=lambda p: p.seen or datetime.datetime.min, reverse=True)

    def get(self, uuid):
        """The player with this ID; without one (or an unknown one) whoever played last. None when there is nobody."""
        return next((p for p in self.players if p.uuid == uuid), self.players[0] if self.players else None)

    def changed_on_disk(self):
        try:
            with open(self.path, 'rb') as f:
                return f.read() != self.original
        except FileNotFoundError:
            return self.original is not None
        except OSError:
            return True

    def edited_bytes(self, player, name=None, coins=None, bag=None):
        """players.txt with one player's new values; every other byte stays."""
        f = list(player.fields)
        if name is not None:
            if not name.strip() or any(ord(ch) < 32 for ch in name):
                raise ValueError('Name must be non-empty with no control characters')
            f[-1] = name
            if self.version >= 3:           # chosen by the player: the name their game sends does not replace it
                f[F_CHOSEN] = str(int(f[F_CHOSEN] or 0) | 1) if (f[F_CHOSEN] or '0').isdigit() else '1'
        if coins is not None or bag is not None:
            if player.bag is None or bag is not None and len(bag) != BAG_BYTES:
                raise ValueError('This player has no bag that can be edited')
            if coins is not None:
                f[F_COINS] = str(coins)
            if bag is not None:
                f[F_BAG] = bytes(bag).hex()
        lines = self.original.decode('utf-8').split('\n')
        end = '\r' if lines[player.line_no].endswith('\r') else ''
        lines[player.line_no] = '\t'.join(f) + end
        return '\n'.join(lines).encode('utf-8')

    def write(self, blob, server_dir=None):
        path = os.path.join(server_dir or self.dir, PLAYERS)
        with open(path + '.tmp', 'wb') as f:
            f.write(blob)
        os.replace(path + '.tmp', path)
        with open(path, 'rb') as f:
            if f.read() != blob:
                raise ValueError('Verification after write failed')

    def copy_whole(self, out):
        """A copy of the whole world folder, without its logs and the server's own backups."""
        def skip(d, names):
            return [n for n in names if n.lower().endswith(('.log', '.tmp')) or n.startswith('world-logs-') or '.work.' in n
                    or n == 'backups' and os.path.basename(d) == SERVER_DIR]
        root, out = os.path.abspath(self.root), os.path.abspath(out)
        if os.path.normcase(out + os.sep).startswith(os.path.normcase(root + os.sep)):
            raise ValueError('Choose a folder outside the world')
        shutil.copytree(root, out, dirs_exist_ok=True, ignore=skip)


def backup_name(folder):
    """What a backup's folder name ends with: the world's name, so its backups can be told apart. '' for other saves."""
    w = World.find(folder)
    return '_' + re.sub(r'[^\w \-]', '', w.name).strip() if w and w.root else ''


def copy_save(folder, dst):
    """Copy a save folder; a co-op world's players come along in a world-server folder inside the copy."""
    shutil.copytree(folder, dst)
    w = World.find(folder)
    if w and w.root:
        copy_players(w.dir, os.path.join(dst, SERVER_DIR))


def copy_players(src, dst):
    for n in KEPT:
        p = os.path.join(src, n)
        if os.path.isfile(p):
            os.makedirs(dst, exist_ok=True)
            shutil.copy2(p, os.path.join(dst, n))
