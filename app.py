import discord
from discord.ext import commands
from discord import app_commands
import asyncio
import os
from datetime import datetime
import io
import json
from collections import defaultdict, deque
import time

# ─── DISPLAY ICONS ──────────────────────────────────────────────────────────────
EMOJI_SCAM   = "🚫"   # scam / caution / blacklist
EMOJI_VOUCH  = "✅"   # vouch / legit / verified / complete
EMOJI_WARN   = "⚠️"  # warnings
EMOJI_SEARCH = "🔍"   # .w / whois / search

VOUCH_DB_FILE = "vouch_data.json"
TICKETS_DB_FILE = "tickets_db.json"

def load_vouch_data():
    try:
        if os.path.exists(VOUCH_DB_FILE):
            with open(VOUCH_DB_FILE, 'r') as f:
                return {int(k): v for k, v in json.load(f).items()}
        return {}
    except Exception as e:
        print(f"Error loading vouch data: {e}")
        return {}

def save_vouch_data():
    try:
        with open(VOUCH_DB_FILE, 'w') as f:
            json.dump({str(k): v for k, v in vouch_data.items()}, f, indent=2)
    except Exception as e:
        print(f"Error saving vouch data: {e}")

def load_tickets_db():
    try:
        if os.path.exists(TICKETS_DB_FILE):
            with open(TICKETS_DB_FILE, 'r') as f:
                data = json.load(f)
            mm     = {int(k): v for k, v in data.get("mm", {}).items()}
            support= {int(k): v for k, v in data.get("support", {}).items()}
            index  = {int(k): v for k, v in data.get("index", {}).items()}
            for d in [mm, support, index]:
                for t in d.values():
                    if isinstance(t.get("created_at"), str):
                        try:    t["created_at"] = datetime.fromisoformat(t["created_at"])
                        except: t["created_at"] = datetime.utcnow()
            return mm, support, index
        return {}, {}, {}
    except Exception as e:
        print(f"Error loading tickets DB: {e}")
        return {}, {}, {}

def save_tickets_db():
    try:
        def serialize(d):
            out = {}
            for k, v in d.items():
                entry = dict(v)
                if isinstance(entry.get("created_at"), datetime):
                    entry["created_at"] = entry["created_at"].isoformat()
                entry.pop("messages", None)
                out[str(k)] = entry
            return out
        with open(TICKETS_DB_FILE, 'w') as f:
            json.dump({"mm": serialize(active_tickets), "support": serialize(active_support_tickets), "index": serialize(active_index_tickets)}, f, indent=2)
    except Exception as e:
        print(f"Error saving tickets DB: {e}")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix='$', intents=intents, help_command=None)

@bot.before_invoke
async def _set_config_guild(ctx):
    """Set CONFIG guild context before every prefix command."""
    if ctx.guild:
        CONFIG.set_guild(ctx.guild.id)

async def _interaction_guild_setup(interaction: discord.Interaction):
    """Set CONFIG guild context for interactions (buttons, selects, modals)."""
    if interaction.guild:
        CONFIG.set_guild(interaction.guild.id)

bot.tree.on_interaction = _interaction_guild_setup  # type: ignore

_DEFAULT_CONFIG = {
    "MIDDLEMAN_ROLE_ID":        1471834637373407387,
    "LEAD_COORD_ROLE_ID":       1471834602980249644,
    "TRUSTED_TRADER_ROLE_ID":   1471834534113710254,
    "COMPLETE_LOG_CHANNEL_ID":  1475040955240288368,
    "INDEX_CONFIRM_LOG_CHANNEL_ID": 1475701915164737640,
    "SMALL_TRADE_CLAIM_ROLE_ID":1471834637373407387,
    "BIG_TRADE_CLAIM_ROLE_ID":  1471834602980249644,
    "MASSIVE_TRADE_CLAIM_ROLE_ID":1471834534113710254,
    "SMALL_TRADE_PING_ROLE_ID": 1471834637373407387,
    "BIG_TRADE_PING_ROLE_ID":   1471834602980249644,
    "MASSIVE_TRADE_PING_ROLE_ID":1471834534113710254,
    "TICKET_CATEGORY_ID":       1471874614648115336,
    "BIG_TRADE_CATEGORY_ID":    1473641831014076540,
    "MASSIVE_TRADE_CATEGORY_ID":1473642698756980799,
    "LOG_CHANNEL_ID":           1479072475999375370,
    "STAFF_CHAT_ID":            1474462355541987402,
    "VERIFIED_ROLE_ID":         1470188194623525039,
    "TRANSCRIPT_CHANNEL_ID":    1473639492467560612,
    "BAN_PERMS_ROLE_ID":        1472343225883955291,
    "WELCOME_CHANNEL_ID":       1463086849202458705,
    "SUPPORT_CATEGORY_ID":      1471834729249767567,
    "SUPPORT_PING_ROLE_ID":     1471834568955924601,
    "SUPPORT_LOG_CHANNEL_ID":   1473617007906914378,
    "INDEX_CATEGORY_ID":        1475697295424225350,
    "INDEX_PING_ROLE_ID":       1471834534113710254,
    "INDEX_LOG_CHANNEL_ID":     1475697785100697773,
    "SUPREME_ROLE_ID":          1471834534113710254,
    "HITTER_ROLE_ID":           0,   # set via $start — role assigned on $demote
    # Tag happy channel references (set via $start)
    "TICKET_OPEN_CHANNEL_ID":   0,   # channel where hitters open tickets
    "PRICING_CHANNEL_ID":       0,   # rank upgrade pricing channel
    "RULES_CHANNEL_ID":         0,   # server rules channel
    "HITS_CHANNEL_ID":          0,   # hits/submissions channel
    "SERVER_ICON":   "https://media.discordapp.net/attachments/1478761929983000742/1485334396423766119/file_000000002a5c720883c48410a8de1d94.png?ex=69c37734&is=69c225b4&hm=f4d335db0d6b45745968ea63951ea43a9ad0bd08e4fe777023d1568be0059601&=&format=webp&quality=lossless&width=1776&height=1184",
    "SERVER_BANNER": "https://media.discordapp.net/attachments/1478761929983000742/1485334396423766119/file_000000002a5c720883c48410a8de1d94.png?ex=69c37734&is=69c225b4&hm=f4d335db0d6b45745968ea63951ea43a9ad0bd08e4fe777023d1568be0059601&=&format=webp&quality=lossless&width=1776&height=1184",
}

class GuildAwareConfig:
    """
    Drop-in replacement for the CONFIG dict.
    When a guild_id is set (via .set_guild(id)), lookups check guild_configs first.
    Falls back to _DEFAULT_CONFIG transparently.
    """
    _current_guild: int = 0

    def set_guild(self, guild_id: int):
        self._current_guild = guild_id or 0

    def clear_guild(self):
        self._current_guild = 0

    def __getitem__(self, key: str):
        gid = self._current_guild
        if gid and gid in guild_configs:
            val = guild_configs[gid].get(key)
            if val is not None:
                return val
        return _DEFAULT_CONFIG[key]

    def get(self, key: str, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def __contains__(self, key: str):
        return key in _DEFAULT_CONFIG

    def items(self):
        return _DEFAULT_CONFIG.items()

    def keys(self):
        return _DEFAULT_CONFIG.keys()

CONFIG = GuildAwareConfig()


# ─── PER-GUILD CONFIG SYSTEM ────────────────────────────────────────────────────
# Each guild can override CONFIG values via .start
# Stored in guild_configs.json as { "guild_id": { "KEY": value, ... } }

GUILD_CONFIG_FILE = "guild_configs.json"

def _load_guild_configs() -> dict:
    try:
        if os.path.exists(GUILD_CONFIG_FILE):
            with open(GUILD_CONFIG_FILE, "r") as f:
                return {int(k): v for k, v in json.load(f).items()}
    except Exception as e:
        print(f"[GuildConfig] Load error: {e}")
    return {}

def _save_guild_configs():
    try:
        with open(GUILD_CONFIG_FILE, "w") as f:
            json.dump({str(k): v for k, v in guild_configs.items()}, f, indent=2)
    except Exception as e:
        print(f"[GuildConfig] Save error: {e}")

guild_configs: dict = _load_guild_configs()

def get_config(guild_id: int, key: str):
    if guild_id and guild_id in guild_configs:
        val = guild_configs[guild_id].get(key)
        if val is not None:
            return val
    return CONFIG.get(key)

def set_guild_config(guild_id: int, key: str, value):
    if guild_id not in guild_configs:
        guild_configs[guild_id] = {}
    guild_configs[guild_id][key] = value
    _save_guild_configs()


# ═════════════════════════════════════════════════════════════════════════════
#  .START  —  FULL THREE-PHASE SETUP WIZARD
# ═════════════════════════════════════════════════════════════════════════════
#
#  PHASE 1 — Core channels & roles (tick through START_STEPS list, 5 per page)
#  PHASE 2 — Staff role builder: tell the bot which roles exist in this server
#             and what their Discord role IDs are
#  PHASE 3 — Permission matrix: for each staff role, pick which roles it can
#             promote/demote; plus pick which role can use .warn
#
# ─────────────────────────────────────────────────────────────────────────────

START_STEPS = [
    # ── Ping Roles ────────────────────────────────────────────────────────────
    ("Small Trade Ping Role",     "SMALL_TRADE_PING_ROLE_ID",     "role"),
    ("Big Trade Ping Role",       "BIG_TRADE_PING_ROLE_ID",       "role"),
    ("Massive Trade Ping Role",   "MASSIVE_TRADE_PING_ROLE_ID",   "role"),
    ("Support Ping Role",         "SUPPORT_PING_ROLE_ID",         "role"),
    ("Index Ping Role",           "INDEX_PING_ROLE_ID",           "role"),
    # ── Demotion Roles ────────────────────────────────────────────────────────
    ("Verified / Hitter Role",    "VERIFIED_ROLE_ID",             "role"),
    ("Hitter Role (demote target)","HITTER_ROLE_ID",              "role"),
    # ── Log / Utility Channels ────────────────────────────────────────────────
    ("Log Channel",               "LOG_CHANNEL_ID",               "channel"),
    ("Complete Log Channel",      "COMPLETE_LOG_CHANNEL_ID",      "channel"),
    ("Support Log Channel",       "SUPPORT_LOG_CHANNEL_ID",       "channel"),
    ("Index Log Channel",         "INDEX_LOG_CHANNEL_ID",         "channel"),
    ("Index Confirm Log Channel", "INDEX_CONFIRM_LOG_CHANNEL_ID", "channel"),
    ("Transcript Channel",        "TRANSCRIPT_CHANNEL_ID",        "channel"),
    ("Staff Chat Channel",        "STAFF_CHAT_ID",                "channel"),
    ("Welcome Channel",           "WELCOME_CHANNEL_ID",           "channel"),
    # ── Partner Guide Channels (used in $tag happy) ───────────────────────────
    ("Ticket Open Channel",       "TICKET_OPEN_CHANNEL_ID",       "channel"),
    ("Pricing Channel",           "PRICING_CHANNEL_ID",           "channel"),
    ("Rules Channel",             "RULES_CHANNEL_ID",             "channel"),
    ("Hits / Submissions Channel","HITS_CHANNEL_ID",              "channel"),
    # ── Ticket Categories ─────────────────────────────────────────────────────
    ("Ticket Category",           "TICKET_CATEGORY_ID",           "category"),
    ("Big Trade Category",        "BIG_TRADE_CATEGORY_ID",        "category"),
    ("Massive Trade Category",    "MASSIVE_TRADE_CATEGORY_ID",    "category"),
    ("Support Category",          "SUPPORT_CATEGORY_ID",          "category"),
    ("Index Category",            "INDEX_CATEGORY_ID",            "category"),
]
PAGE_SIZE = 5


# ── Phase 1 helpers ───────────────────────────────────────────────────────────

def _p1_embed(guild_id: int, page: int, total_pages: int) -> discord.Embed:
    start = page * PAGE_SIZE
    items = START_STEPS[start: start + PAGE_SIZE]
    done  = sum(1 for _, k, _ in START_STEPS if guild_configs.get(guild_id, {}).get(k))
    lines = []
    for label, key, kind in items:
        val = guild_configs.get(guild_id, {}).get(key)
        tick = "\u2705" if val else "\u2b1c"
        lines.append(f"{tick}  **{label}**" + (f" — `{val}`" if val else " — *not set*"))
    e = discord.Embed(
        title=f"\u2699\ufe0f  Setup Phase 1 — Page {page+1}/{total_pages}",
        description="\n".join(lines) + "\n\n*Select a setting below, then paste its ID in the popup.*",
        color=0x5865F2, timestamp=datetime.utcnow(),
    )
    e.set_footer(text=f"✦ TradeGG  ·  {done}/{len(START_STEPS)} configured  ·  Phase 1: Channels & Roles")
    return e


class P1ItemSelect(discord.ui.Select):
    def __init__(self, guild_id: int, page: int):
        self.guild_id = guild_id
        self.page     = page
        start = page * PAGE_SIZE
        items = START_STEPS[start: start + PAGE_SIZE]
        options = [
            discord.SelectOption(
                label=label, value=str(i + start),
                description=kind.capitalize(),
                emoji="\u2705" if guild_configs.get(guild_id, {}).get(key) else "\u2b1c",
            )
            for i, (label, key, kind) in enumerate(items)
        ]
        super().__init__(placeholder="Select a setting to configure...", options=options, row=0)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user != self.view.invoker:
            await interaction.response.send_message("\u274c Only the person who ran `$start` can use this.", ephemeral=True); return
        idx = int(self.values[0])
        label, key, kind = START_STEPS[idx]
        await interaction.response.send_modal(P1Modal(
            guild_id=self.guild_id, idx=idx, label=label, key=key, kind=kind,
            page=self.page, parent_view=self.view,
        ))


class P1Modal(discord.ui.Modal):
    def __init__(self, guild_id, idx, label, key, kind, page, parent_view):
        super().__init__(title=f"Set: {label}")
        self.guild_id    = guild_id
        self.cfg_key     = key
        self.kind        = kind
        self.page        = page
        self.parent_view = parent_view
        hints = {"role": "Right-click role → Copy ID", "channel": "Right-click channel → Copy ID", "category": "Right-click category → Copy ID"}
        self.field = discord.ui.TextInput(label=f"{label} ID", placeholder=hints.get(kind, "Paste ID here"), required=True, max_length=25)
        self.add_item(self.field)

    async def on_submit(self, interaction: discord.Interaction):
        raw = self.field.value.strip()
        try:
            val = int(raw)
        except ValueError:
            await interaction.response.send_message(f"\u274c `{raw}` is not a valid ID.", ephemeral=True); return
        guild = interaction.guild
        if self.kind == "role" and not guild.get_role(val):
            await interaction.response.send_message(f"\u274c Role `{val}` not found in this server.", ephemeral=True); return
        if self.kind in ("channel", "category") and not guild.get_channel(val):
            await interaction.response.send_message(f"\u274c Channel/Category `{val}` not found.", ephemeral=True); return
        set_guild_config(self.guild_id, self.cfg_key, val)
        total = (len(START_STEPS) + PAGE_SIZE - 1) // PAGE_SIZE
        await interaction.response.edit_message(embed=_p1_embed(self.guild_id, self.page, total), view=self.parent_view)


class P1View(discord.ui.View):
    def __init__(self, guild_id: int, page: int, invoker: discord.Member):
        super().__init__(timeout=600)
        self.invoker  = invoker
        self.guild_id = guild_id
        total = (len(START_STEPS) + PAGE_SIZE - 1) // PAGE_SIZE
        self.add_item(P1ItemSelect(guild_id, page))
        self._add_nav(guild_id, page, total, invoker)

    def _add_nav(self, gid, page, total, invoker):
        class BackBtn(discord.ui.Button):
            async def callback(s, interaction):
                if interaction.user != s.view.invoker:
                    await interaction.response.send_message("\u274c Not your setup.", ephemeral=True); return
                v = P1View(gid, page - 1, invoker)
                await interaction.response.edit_message(embed=_p1_embed(gid, page - 1, total), view=v)
        class NextBtn(discord.ui.Button):
            async def callback(s, interaction):
                if interaction.user != s.view.invoker:
                    await interaction.response.send_message("\u274c Not your setup.", ephemeral=True); return
                nxt = page + 1
                if nxt >= total:
                    # Transition to Phase 2
                    v = P2View(gid, interaction.guild, 0, invoker)
                    await interaction.response.edit_message(embed=_p2_embed(gid, interaction.guild, 0), view=v)
                else:
                    v = P1View(gid, nxt, invoker)
                    await interaction.response.edit_message(embed=_p1_embed(gid, nxt, total), view=v)
        back = BackBtn(label="\u2b05\ufe0f Back", style=discord.ButtonStyle.grey, row=1, disabled=(page == 0))
        nxt_label = "Next \u27a1\ufe0f" if page < total - 1 else "Next Phase \u27a1\ufe0f"
        nxt  = NextBtn(label=nxt_label, style=discord.ButtonStyle.green, row=1)
        self.add_item(back)
        self.add_item(nxt)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


# ── Phase 2 — Role permission setup (auto-detected roles, pick perms per role) ─
# Bot reads all roles from the guild. User picks a role from the dropdown, then
# selects which permissions that role has (claim small/big/massive/index, warn, ban).
# Replaces the old "tick staff roles" flow — roles are registered automatically when
# permissions are assigned.

ALL_ROLE_PERMS = [
    ("claim_small",   "Claim Small Tickets"),
    ("claim_big",     "Claim Big Tickets"),
    ("claim_massive", "Claim Massive Tickets"),
    ("claim_index",   "Claim Index Tickets"),
    ("warn",          "Issue Warnings (.warn)"),
    ("ban",           "Ban Users (.manageban)"),
]

P2_PAGE_SIZE = 20

def _get_selectable_roles(guild: discord.Guild) -> list:
    """Return all non-@everyone roles sorted by position descending (highest first)."""
    return [r for r in sorted(guild.roles, key=lambda x: x.position, reverse=True) if r.name != "@everyone"]


def _p2_embed(guild_id: int, guild: discord.Guild, page: int = 0) -> discord.Embed:
    role_perms  = guild_configs.get(guild_id, {}).get("ROLE_PERMISSIONS_V2", {})
    all_roles   = _get_selectable_roles(guild)
    total_pages = max(1, (len(all_roles) + P2_PAGE_SIZE - 1) // P2_PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))

    if role_perms:
        lines = []
        for rname, perms in role_perms.items():
            perm_labels = [lbl for key, lbl in ALL_ROLE_PERMS if key in perms]
            lines.append(f"✅  **{rname}** — " + (", ".join(f"`{l}`" for l in perm_labels) if perm_labels else "*no perms*"))
        summary = "\n".join(lines)
    else:
        summary = "*No role permissions configured yet.*"

    e = discord.Embed(
        title=f"⚙️  Setup Phase 2 — Role Permissions  (page {page+1}/{total_pages})",
        description=(
            "**Step 1:** Pick a role from the dropdown.\n"
            "**Step 2:** Use the buttons to assign what that role can do.\n\n"
            "**Currently configured:**\n" + summary
        ),
        color=0x5865F2, timestamp=datetime.utcnow(),
    )
    e.set_footer(text=f"✦ TradeGG  ·  {len(role_perms)} role(s) configured  ·  Phase 2: Role Permissions")
    return e


class P2RoleDropdown(discord.ui.Select):
    """Picks a single role to configure permissions for."""
    def __init__(self, guild_id: int, guild: discord.Guild, page: int):
        self.guild_id = guild_id
        self.page     = page
        all_roles     = _get_selectable_roles(guild)
        start         = page * P2_PAGE_SIZE
        chunk         = all_roles[start: start + P2_PAGE_SIZE]
        role_perms    = guild_configs.get(guild_id, {}).get("ROLE_PERMISSIONS_V2", {})
        options = [
            discord.SelectOption(
                label=r.name[:100],
                value=str(r.id),
                description=f"ID: {r.id}" + (" ✅" if r.name in role_perms else ""),
            )
            for r in chunk
        ]
        if not options:
            options = [discord.SelectOption(label="(no roles on this page)", value="__empty__")]
        super().__init__(placeholder="Select a role to configure...", options=options, min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user != self.view.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        if self.values[0] == "__empty__":
            await interaction.response.send_message("❌ No roles on this page.", ephemeral=True); return
        rid  = int(self.values[0])
        role = interaction.guild.get_role(rid)
        if not role:
            await interaction.response.send_message("❌ Role not found.", ephemeral=True); return
        self.view.selected_role_id   = rid
        self.view.selected_role_name = role.name
        role_perms = guild_configs.get(self.guild_id, {}).get("ROLE_PERMISSIONS_V2", {})
        current    = role_perms.get(role.name, [])
        # Show perm assignment view
        v = P2PermView(self.guild_id, interaction.guild, self.page, self.view.invoker, rid, role.name, current)
        e = discord.Embed(
            title=f"⚙️  Set Permissions — {role.name}",
            description=(
                "Select all the permissions this role should have, then press **Save**.\n\n"
                + "\n".join(f"{'✅' if k in current else '⬜'}  {lbl}" for k, lbl in ALL_ROLE_PERMS)
            ),
            color=0x5865F2, timestamp=datetime.utcnow(),
        )
        e.set_footer(text="✦ TradeGG  ·  Phase 2: Role Permissions")
        await interaction.response.edit_message(embed=e, view=v)


class P2PermSelect(discord.ui.Select):
    """Multi-select of available permissions for a role."""
    def __init__(self, current_perms: list):
        options = [
            discord.SelectOption(label=lbl, value=key, default=(key in current_perms))
            for key, lbl in ALL_ROLE_PERMS
        ]
        super().__init__(
            placeholder="Select permissions for this role...",
            options=options,
            min_values=0,
            max_values=len(options),
            row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.user != self.view.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        self.view.chosen_perms = list(self.values)
        await interaction.response.defer()


class P2PermView(discord.ui.View):
    def __init__(self, guild_id, guild, page, invoker, role_id, role_name, current_perms):
        super().__init__(timeout=600)
        self.guild_id      = guild_id
        self.guild         = guild
        self.page          = page
        self.invoker       = invoker
        self.role_id       = role_id
        self.role_name     = role_name
        self.chosen_perms  = list(current_perms)
        self.add_item(P2PermSelect(current_perms))

    @discord.ui.button(label="✅ Save", style=discord.ButtonStyle.green, row=1)
    async def save(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        if self.guild_id not in guild_configs:
            guild_configs[self.guild_id] = {}
        perms = guild_configs[self.guild_id].get("ROLE_PERMISSIONS_V2", {})
        if self.chosen_perms:
            perms[self.role_name] = self.chosen_perms
        else:
            perms.pop(self.role_name, None)
        # Also keep ROLE_IDS in sync for backward compat
        role_ids = guild_configs[self.guild_id].get("ROLE_IDS", {})
        if self.chosen_perms:
            role_ids[self.role_name] = self.role_id
        else:
            role_ids.pop(self.role_name, None)
        guild_configs[self.guild_id]["ROLE_PERMISSIONS_V2"] = perms
        guild_configs[self.guild_id]["ROLE_IDS"] = role_ids
        _save_guild_configs()
        v = P2View(self.guild_id, interaction.guild, self.page, self.invoker)
        await interaction.response.edit_message(embed=_p2_embed(self.guild_id, interaction.guild, self.page), view=v)

    @discord.ui.button(label="🗑️ Clear / Remove Role", style=discord.ButtonStyle.red, row=1)
    async def clear(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        if self.guild_id not in guild_configs:
            guild_configs[self.guild_id] = {}
        guild_configs[self.guild_id].get("ROLE_PERMISSIONS_V2", {}).pop(self.role_name, None)
        guild_configs[self.guild_id].get("ROLE_IDS", {}).pop(self.role_name, None)
        _save_guild_configs()
        v = P2View(self.guild_id, interaction.guild, self.page, self.invoker)
        await interaction.response.edit_message(embed=_p2_embed(self.guild_id, interaction.guild, self.page), view=v)

    @discord.ui.button(label="← Back", style=discord.ButtonStyle.grey, row=1)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        v = P2View(self.guild_id, interaction.guild, self.page, self.invoker)
        await interaction.response.edit_message(embed=_p2_embed(self.guild_id, interaction.guild, self.page), view=v)


class P2View(discord.ui.View):
    def __init__(self, guild_id: int, guild: discord.Guild, page: int, invoker: discord.Member):
        super().__init__(timeout=600)
        self.invoker       = invoker
        self.guild_id      = guild_id
        self.page          = page
        all_roles          = _get_selectable_roles(guild)
        total_pages        = max(1, (len(all_roles) + P2_PAGE_SIZE - 1) // P2_PAGE_SIZE)
        self.total_pages   = total_pages
        self.selected_role_id   = None
        self.selected_role_name = None
        self.add_item(P2RoleDropdown(guild_id, guild, page))

    @discord.ui.button(label="⬅️ Prev Roles", style=discord.ButtonStyle.grey, row=1)
    async def prev_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        np = max(0, self.page - 1)
        v  = P2View(self.guild_id, interaction.guild, np, self.invoker)
        await interaction.response.edit_message(embed=_p2_embed(self.guild_id, interaction.guild, np), view=v)

    @discord.ui.button(label="Next Roles ➡️", style=discord.ButtonStyle.grey, row=1)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        np = min(self.total_pages - 1, self.page + 1)
        v  = P2View(self.guild_id, interaction.guild, np, self.invoker)
        await interaction.response.edit_message(embed=_p2_embed(self.guild_id, interaction.guild, np), view=v)

    @discord.ui.button(label="⬅️ Back to Phase 1", style=discord.ButtonStyle.grey, row=2)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        total = (len(START_STEPS) + PAGE_SIZE - 1) // PAGE_SIZE
        v = P1View(self.guild_id, total - 1, self.invoker)
        await interaction.response.edit_message(embed=_p1_embed(self.guild_id, total - 1, total), view=v)

    @discord.ui.button(label="Next Phase ➡️", style=discord.ButtonStyle.blurple, row=2)
    async def next_phase(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        role_perms = guild_configs.get(self.guild_id, {}).get("ROLE_PERMISSIONS_V2", {})
        if not role_perms:
            await interaction.response.send_message("❌ Please configure at least one role's permissions first.", ephemeral=True); return
        v = P3View(self.guild_id, interaction.guild, self.invoker)
        await interaction.response.edit_message(embed=_p3_embed(self.guild_id, interaction.guild), view=v)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


# ── Phase 3 — Permission matrix + warn role ───────────────────────────────────
# For each staff role, user picks which roles it can promote/demote.
# ── Phase 3 — Promotion permissions (which roles can promote to which) ────────
# For each configured staff role, select which other roles it can promote/demote.
# The warn role is also set here via a simple dropdown.

def _p3_embed(guild_id: int, guild: discord.Guild) -> discord.Embed:
    role_perms_v2 = guild_configs.get(guild_id, {}).get("ROLE_PERMISSIONS_V2", {})
    promote_perms = guild_configs.get(guild_id, {}).get("PROMOTE_PERMISSIONS", {})

    lines = []
    for rname in role_perms_v2:
        targets = promote_perms.get(rname, [])
        if targets:
            lines.append(f"✅  **{rname}** can promote/demote: " + ", ".join(f"`{t}`" for t in targets))
        else:
            lines.append(f"⬜  **{rname}** — *no promote perms set*")

    e = discord.Embed(
        title="⚙️  Setup Phase 3 — Promotion Permissions",
        description=(
            "For each staff role, select which roles they are allowed to promote or demote.\n\n"
            + ("\n".join(lines) if lines else "*No roles configured yet — go back to Phase 2 first.*")
        ),
        color=0x5865F2, timestamp=datetime.utcnow(),
    )
    e.set_footer(text="✦ TradeGG  ·  Phase 3: Promotion Permissions")
    return e


class P3RoleDropdown(discord.ui.Select):
    """Pick which staff role to configure promotion perms for."""
    def __init__(self, guild_id: int, guild: discord.Guild):
        self.guild_id = guild_id
        role_perms_v2 = guild_configs.get(guild_id, {}).get("ROLE_PERMISSIONS_V2", {})
        promote_perms = guild_configs.get(guild_id, {}).get("PROMOTE_PERMISSIONS", {})
        options = [
            discord.SelectOption(
                label=name[:100],
                value=name,
                description="✅ Has promote perms" if name in promote_perms else "⬜ No promote perms",
            )
            for name in list(role_perms_v2.keys())[:25]
        ]
        if not options:
            options = [discord.SelectOption(label="(no roles configured)", value="__empty__")]
        super().__init__(placeholder="Select a role to set promotion perms...", options=options, min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user != self.view.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        if self.values[0] == "__empty__":
            await interaction.response.send_message("❌ No roles configured yet.", ephemeral=True); return
        role_name = self.values[0]
        role_perms_v2 = guild_configs.get(self.guild_id, {}).get("ROLE_PERMISSIONS_V2", {})
        promote_perms = guild_configs.get(self.guild_id, {}).get("PROMOTE_PERMISSIONS", {})
        current = promote_perms.get(role_name, [])
        v = P3PromotePermView(self.guild_id, interaction.guild, self.view.invoker, role_name, list(role_perms_v2.keys()), current)
        e = discord.Embed(
            title=f"⚙️  Promotion Perms — {role_name}",
            description=(
                f"Select which roles **{role_name}** can promote/demote.\n"
                "(Leave empty to remove all promote perms for this role.)\n\n"
                + "\n".join(f"{'✅' if r in current else '⬜'}  `{r}`" for r in role_perms_v2 if r != role_name)
            ),
            color=0x5865F2, timestamp=datetime.utcnow(),
        )
        e.set_footer(text="✦ TradeGG  ·  Phase 3: Promotion Permissions")
        await interaction.response.edit_message(embed=e, view=v)


class P3PromoteSelect(discord.ui.Select):
    def __init__(self, all_roles: list, current: list, this_role: str):
        others = [r for r in all_roles if r != this_role]
        options = [
            discord.SelectOption(label=r[:100], value=r, default=(r in current))
            for r in others[:25]
        ]
        if not options:
            options = [discord.SelectOption(label="(no other roles)", value="__none__")]
        super().__init__(
            placeholder="Select roles this role can promote/demote...",
            options=options,
            min_values=0,
            max_values=len(options),
            row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.user != self.view.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        self.view.chosen = [v for v in self.values if v != "__none__"]
        await interaction.response.defer()


class P3PromotePermView(discord.ui.View):
    def __init__(self, guild_id, guild, invoker, role_name, all_roles, current):
        super().__init__(timeout=600)
        self.guild_id  = guild_id
        self.invoker   = invoker
        self.role_name = role_name
        self.chosen    = list(current)
        self.add_item(P3PromoteSelect(all_roles, current, role_name))

    @discord.ui.button(label="✅ Save", style=discord.ButtonStyle.green, row=1)
    async def save(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        if self.guild_id not in guild_configs:
            guild_configs[self.guild_id] = {}
        pp = guild_configs[self.guild_id].get("PROMOTE_PERMISSIONS", {})
        if self.chosen:
            pp[self.role_name] = self.chosen
        else:
            pp.pop(self.role_name, None)
        guild_configs[self.guild_id]["PROMOTE_PERMISSIONS"] = pp
        _save_guild_configs()
        v = P3View(self.guild_id, interaction.guild, self.invoker)
        await interaction.response.edit_message(embed=_p3_embed(self.guild_id, interaction.guild), view=v)

    @discord.ui.button(label="← Back", style=discord.ButtonStyle.grey, row=1)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        v = P3View(self.guild_id, interaction.guild, self.invoker)
        await interaction.response.edit_message(embed=_p3_embed(self.guild_id, interaction.guild), view=v)


class P3View(discord.ui.View):
    def __init__(self, guild_id: int, guild: discord.Guild, invoker: discord.Member):
        super().__init__(timeout=600)
        self.invoker  = invoker
        self.guild_id = guild_id
        self.add_item(P3RoleDropdown(guild_id, guild))

    @discord.ui.button(label="\u2b05\ufe0f Back", style=discord.ButtonStyle.grey, row=2)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.invoker:
            await interaction.response.send_message("\u274c Not your setup.", ephemeral=True); return
        v = P2View(self.guild_id, interaction.guild, 0, self.invoker)
        await interaction.response.edit_message(embed=_p2_embed(self.guild_id, interaction.guild, 0), view=v)

    @discord.ui.button(label="✅ Finish Setup", style=discord.ButtonStyle.blurple, row=2)
    async def finish(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.invoker:
            await interaction.response.send_message("❌ Not your setup.", ephemeral=True); return
        gc            = guild_configs.get(self.guild_id, {})
        role_perms_v2 = gc.get("ROLE_PERMISSIONS_V2", {})
        promote_perms = gc.get("PROMOTE_PERMISSIONS", {})

        p1_lines = []
        for label, key, _ in START_STEPS:
            val = gc.get(key)
            p1_lines.append(("✅" if val else "⬜") + f"  {label}")

        perm_lines = []
        for rname, perms in role_perms_v2.items():
            perm_labels = [lbl for key, lbl in ALL_ROLE_PERMS if key in perms]
            perm_lines.append(f"✅  **{rname}**: " + ", ".join(perm_labels or ["*none*"]))

        promote_lines = []
        for rname, targets in promote_perms.items():
            promote_lines.append(f"✅  **{rname}** → " + ", ".join(targets))

        done_e = discord.Embed(
            title="✅  TradeGG ✦ Setup Complete!",
            color=0x57F287, timestamp=datetime.utcnow(),
        )
        done_e.add_field(name="📌 Channels & Roles", value="\n".join(p1_lines)[:1000],                          inline=False)
        done_e.add_field(name="🎭 Role Permissions", value=("\n".join(perm_lines) or "*None set*")[:500],        inline=False)
        done_e.add_field(name="⬆️ Promote Perms",    value=("\n".join(promote_lines) or "*None set*")[:500],    inline=False)
        done_e.set_footer(text="✦ TradeGG  ·  Run .start again to update any setting")
        await interaction.response.edit_message(embed=done_e, view=None)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


# ── .start command ────────────────────────────────────────────────────────────

@bot.command(name="start")
@commands.has_permissions(administrator=True)
async def start_setup(ctx):
    """Interactive server setup wizard. Assigns all roles, channels, and permissions."""
    try:
        await ctx.message.delete()
    except Exception:
        pass
    gid   = ctx.guild.id
    total = (len(START_STEPS) + PAGE_SIZE - 1) // PAGE_SIZE
    intro_e = discord.Embed(
        title="⚙️  TradeGG ✦ Server Setup",
        description=(
            "**✦ Welcome to TradeGG Setup ✦**\nThis wizard configures the bot for **this server** in 3 phases:\n\n"
            "**Phase 1** — Assign channels, categories and key roles (log IDs, ticket categories, etc.)\n"
            "**Phase 2** — For each role, select what permissions it has: claim small/big/massive/index tickets, warn, ban\n"
            "**Phase 3** — For each role, select which roles it can promote/demote\n\n"
            f"Phase 1 has {len(START_STEPS)} settings across {total} pages. Any skipped setting uses the bot default."
        ),
        color=0x5865F2, timestamp=datetime.utcnow(),
    )
    intro_e.set_footer(text="✦ TradeGG  ·  Admin only  ·  Times out in 10 min")
    await ctx.send(embed=intro_e)
    v = P1View(gid, 0, ctx.author)
    await ctx.send(embed=_p1_embed(gid, 0, total), view=v)

@start_setup.error
async def start_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("\u274c Administrator only.", delete_after=5)


active_tickets         = {}
active_support_tickets = {}
active_index_tickets   = {}
blacklist              = set()
verified_users         = set()
afk_users              = {}

_mm, _sup, _idx = load_tickets_db()
active_tickets.update(_mm)
active_support_tickets.update(_sup)
active_index_tickets.update(_idx)

SERVER_RULES = [
    {"number":1,"title":"Be Respectful","description":"Treat everyone with kindness how you would also like to be treated."},
    {"number":2,"title":"No NSFW or Inappropriate Content","description":"Keep things clean."},
    {"number":3,"title":"Use Common Sense","description":"Don't look for loopholes in the rules-just follow them."},
    {"number":4,"title":"No Spam or Self-Promo","description":"No advertising or spam without permission from the Heads of Security."},
    {"number":5,"title":"Respect Privacy","description":"Don't leak private info."},
    {"number":6,"title":"Follow Staff Instructions","description":"Respect all staff-they are here to help, and any abuse will be dealt with severely."},
    {"number":7,"title":"No Unapproved Bots or Exploits","description":"Don't use or abuse unauthorized bots."},
    {"number":8,"title":"Stay in the Right Channels","description":"Use channels appropriately."},
    {"number":9,"title":"Do not Scam","description":"Any scams or attempted scams will result in a ban from the server and the website."},
]

def is_staff(member: discord.Member) -> bool:
    if member.guild_permissions.administrator: return True
    staff_ids = [CONFIG["MIDDLEMAN_ROLE_ID"], CONFIG["LEAD_COORD_ROLE_ID"], CONFIG["TRUSTED_TRADER_ROLE_ID"], CONFIG["SUPPORT_PING_ROLE_ID"]]
    return any(r.id in staff_ids for r in member.roles)

async def lock_staff_roles(channel, guild):
    for key in ("MIDDLEMAN_ROLE_ID","LEAD_COORD_ROLE_ID","TRUSTED_TRADER_ROLE_ID"):
        role = guild.get_role(CONFIG[key])
        if role: await channel.set_permissions(role, view_channel=True, send_messages=False)

async def unlock_staff_roles(channel, guild):
    for key in ("MIDDLEMAN_ROLE_ID","LEAD_COORD_ROLE_ID","TRUSTED_TRADER_ROLE_ID"):
        role = guild.get_role(CONFIG[key])
        if role: await channel.set_permissions(role, view_channel=True, send_messages=True)

def _get_claim_roles_for_type(guild, trade_type: str) -> list:
    """Return all guild roles that have the claim_X perm for this trade type."""
    perm_key = {
        'Small Trade':   'claim_small',
        'Big Trade':     'claim_big',
        'Massive Trade': 'claim_massive',
    }.get(trade_type)
    if not perm_key:
        return []
    gid      = guild.id
    perms_v2 = guild_configs.get(gid, {}).get('ROLE_PERMISSIONS_V2', {})
    roles = []
    for role_name, role_perms in perms_v2.items():
        if perm_key in role_perms:
            role_ids = guild_configs.get(gid, {}).get('ROLE_IDS', {})
            rid = role_ids.get(role_name)
            if rid:
                role = guild.get_role(rid)
                if role:
                    roles.append(role)
    # Admins always see everything — no need to add here
    return roles


async def hide_ticket_from_non_claim_roles(channel, guild, trade_type: str):
    """After a ticket is claimed, hide it from roles that can't claim that type."""
    all_perm_keys = ['claim_small', 'claim_big', 'claim_massive']
    claim_perm    = {
        'Small Trade':   'claim_small',
        'Big Trade':     'claim_big',
        'Massive Trade': 'claim_massive',
    }.get(trade_type)
    gid      = guild.id
    perms_v2 = guild_configs.get(gid, {}).get('ROLE_PERMISSIONS_V2', {})
    role_ids = guild_configs.get(gid, {}).get('ROLE_IDS', {})
    for role_name, role_perms in perms_v2.items():
        rid = role_ids.get(role_name)
        if not rid:
            continue
        role = guild.get_role(rid)
        if not role:
            continue
        # If this role had any claim perm but NOT the one for this ticket type,
        # strip view access (only if they had it via role, not individual override)
        has_any_claim = any(k in role_perms for k in all_perm_keys)
        has_this_claim = claim_perm and claim_perm in role_perms
        if has_any_claim and not has_this_claim:
            try:
                await channel.set_permissions(role, overwrite=None)  # remove overwrite → falls to deny
                await channel.set_permissions(role, view_channel=False)
            except Exception:
                pass


async def save_transcript_and_send(channel: discord.TextChannel, closed_by: discord.Member):
    ticket    = active_tickets.get(channel.id, {})
    guild     = channel.guild
    owner_id  = ticket.get("owner")
    claimer_id= ticket.get("claimed_by")
    owner     = guild.get_member(owner_id)   if owner_id   else None
    claimer   = guild.get_member(claimer_id) if claimer_id else None
    messages  = []
    async for msg in channel.history(limit=None, oldest_first=True):
        messages.append(msg)
    value_display = str(ticket.get('value_raw', ticket.get('value','N/A')))
    lines = [
        f"Transcript for #{channel.name}",
        f"Ticket Creator : {owner.name if owner else owner_id}",
        f"Claimed By     : {claimer.name if claimer else 'Unclaimed'}",
        f"Closed By      : {closed_by.name}",
        f"Closed At      : {datetime.utcnow().strftime('%A, %B %d, %Y %I:%M %p')} UTC",
        f"Trade Type     : {ticket.get('type','N/A')}",
        f"Trade Value    : {value_display}",
        f"Total Messages : {len(messages)}", "", "─"*60, "",
    ]
    for msg in messages:
        ts = msg.created_at.strftime("%Y-%m-%d %H:%M:%S")
        content = msg.content or ""
        if msg.attachments: content += " [Attachments: " + " | ".join(a.url for a in msg.attachments) + "]"
        if msg.embeds:       content += f" [+{len(msg.embeds)} embed(s)]"
        lines.append(f"[{ts}] {msg.author.name} ({msg.author.id}): {content}")
    lines += ["", "─"*60, "⚡ Powered by TradeGG — Trading & MM Server"]
    transcript_text = "\n".join(lines)
    file_obj = discord.File(fp=io.BytesIO(transcript_text.encode("utf-8")), filename=f"transcript-{channel.id}.txt")
    embed = discord.Embed(title=f"📄  Transcript — #{channel.name}", color=0x5865F2, timestamp=datetime.utcnow())
    embed.set_author(name=f"Closed by {closed_by.display_name}", icon_url=closed_by.display_avatar.url)
    embed.add_field(name="🎫  Ticket Creator", value=owner.mention   if owner   else f"`{owner_id}`", inline=True)
    embed.add_field(name="✋  Claimed By",     value=claimer.mention if claimer else "`Unclaimed`",   inline=True)
    embed.add_field(name="🔒  Closed By",      value=closed_by.mention,                              inline=True)
    embed.add_field(name="🕐  Closed At",      value=f"<t:{int(datetime.utcnow().timestamp())}:F>",  inline=True)
    embed.add_field(name="📦  Trade Type",     value=f"`{ticket.get('type','N/A')}`",                inline=True)
    embed.add_field(name="💰  Value",    value=f"`{value_display}`",                           inline=True)
    embed.add_field(name="💬  Messages",       value=f"`{len(messages)}`",                           inline=True)
    embed.set_thumbnail(url=CONFIG["SERVER_ICON"])
    embed.set_footer(text="✦ TradeGG  ·  Transcript", icon_url=CONFIG["SERVER_ICON"])
    tc = bot.get_channel(CONFIG["TRANSCRIPT_CHANNEL_ID"])
    if tc: await tc.send(embed=embed, file=file_obj)
    return transcript_text

async def do_close_mm_ticket(channel: discord.TextChannel, closed_by: discord.Member):
    channel_id = channel.id
    if channel_id not in active_tickets: return
    ticket = active_tickets[channel_id]
    await save_transcript_and_send(channel, closed_by)
    await asyncio.sleep(5)
    if channel_id in active_tickets:
        lc = bot.get_channel(CONFIG["LOG_CHANNEL_ID"])
        if lc:
            owner = channel.guild.get_member(ticket["owner"])
            le = discord.Embed(title="🔒  Ticket Closed ✦ TradeGG", color=0xED4245, timestamp=datetime.utcnow())
            le.set_author(name=f"Closed by {closed_by.display_name}", icon_url=closed_by.display_avatar.url)
            le.add_field(name="📍  Channel",      value=channel.mention,                            inline=True)
            le.add_field(name="👤  Ticket Owner", value=owner.mention if owner else "`Unknown`",    inline=True)
            le.add_field(name="🔒  Closed By",    value=closed_by.mention,                          inline=True)
            le.add_field(name="📦  Trade Type",   value=f"`{ticket['type']}`",                      inline=True)
            le.add_field(name="💰  Value",  value=f"`{str(ticket.get('value_raw','N/A'))}`",  inline=True)
            le.set_footer(text=f"✦ TradeGG  ·  Ticket ID: {channel_id}", icon_url=CONFIG["SERVER_ICON"])
            await lc.send(embed=le)
        del active_tickets[channel_id]
    save_tickets_db()
    await channel.delete()

def make_mm_confirm_view(channel: discord.TextChannel, closed_by_id: int):
    """Returns an ephemeral-safe ConfirmCloseView for MM tickets."""

    class ConfirmCloseView(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=30)

        @discord.ui.button(label="Yes, Close", style=discord.ButtonStyle.red, emoji="✅")
        async def confirm(self, inner: discord.Interaction, btn: discord.ui.Button):
            for item in self.children:
                item.disabled = True
            await inner.response.edit_message(view=self)
            await channel.send("🔒  Saving transcript and closing in **5 seconds**...")
            closed_by = inner.guild.get_member(closed_by_id)
            await do_close_mm_ticket(channel, closed_by or inner.user)

        @discord.ui.button(label="Cancel", style=discord.ButtonStyle.grey, emoji="❌")
        async def cancel(self, inner: discord.Interaction, btn: discord.ui.Button):
            for item in self.children:
                item.disabled = True
            cancelled_embed = discord.Embed(
                title="↩️  Cancelled ✦ No Action Taken",
                description="The ticket close has been cancelled.",
                color=0x23272A
            )
            cancelled_embed.set_footer(text="✦ TradeGG  ·  No action taken", icon_url=CONFIG["SERVER_ICON"])
            await inner.response.edit_message(embed=cancelled_embed, view=self)

        async def on_timeout(self):
            pass  # ephemeral — nothing to edit

    return ConfirmCloseView()


# ─── VERIFICATION ──────────────────────────────────────────────────────────────

class VerificationView(discord.ui.View):
    def __init__(self, user, recruiter=None):
        super().__init__(timeout=60)
        self.user     = user
        self.recruiter= recruiter
        self.value    = None

    @discord.ui.button(label="Accept", style=discord.ButtonStyle.green, custom_id="verify_accept")
    async def accept_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("❌ This verification is not for you!", ephemeral=True); return
        self.value = True
        self.stop()
        role = interaction.guild.get_role(CONFIG["VERIFIED_ROLE_ID"])
        if role: await self.user.add_roles(role)
        verified_users.add(self.user.id)
        e = discord.Embed(title=f"{EMOJI_VOUCH}  Verification Successful", description=f"Verification accepted.\n{datetime.utcnow().strftime('%d/%m/%Y %H:%M')}", color=0x57F287)
        e.set_footer(text="✦ TradeGG  ·  Welcome aboard", icon_url=CONFIG["SERVER_ICON"])
        await interaction.response.edit_message(embed=e, view=None)
        lc = interaction.client.get_channel(CONFIG["LOG_CHANNEL_ID"])
        if lc:
            le = discord.Embed(title=f"{EMOJI_VOUCH}  User Verified", description=f"{self.user.mention} has been verified", color=0x57F287, timestamp=datetime.utcnow())
            le.set_author(name=self.user.display_name, icon_url=self.user.display_avatar.url)
            le.set_thumbnail(url=self.user.display_avatar.url)
            if self.recruiter: le.add_field(name="🤝  Recruited By", value=self.recruiter.mention, inline=True)
            le.set_footer(text=f"✦ TradeGG  ·  ID: {self.user.id}", icon_url=CONFIG["SERVER_ICON"])
            await lc.send(embed=le)
        wc = interaction.client.get_channel(CONFIG["WELCOME_CHANNEL_ID"])
        if wc:
            we = discord.Embed(description=f"✅ **Welcome, {self.user.mention}! You've been verified with TradeGG.**\n\n> 📜 Follow Discord's ToS at all times\n> 🤝 Questions about trades? Ask a middleman\n> 📌 Check <#1471834841925288060> for our services", color=0x5865F2)
            we.set_author(name="Welcome!", icon_url=self.user.display_avatar.url)
            we.set_thumbnail(url=self.user.display_avatar.url)
            we.set_footer(text="✦ TradeGG  ·  Welcome", icon_url=CONFIG["SERVER_ICON"])
            await wc.send(embed=we)
        # Send Partner Guide in channel and DM the new member
        try:
            await interaction.channel.send(embed=_make_tag_happy_embed())
        except Exception:
            pass
        try:
            await self.user.send(embed=_make_tag_happy_embed())
        except Exception:
            pass  # DMs may be closed

    @discord.ui.button(label="Decline", style=discord.ButtonStyle.red, custom_id="verify_decline")
    async def decline_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("❌ This verification is not for you!", ephemeral=True); return
        self.value = False
        self.stop()
        e = discord.Embed(title="↩️  Verification Declined", description="You have declined the offer and have thus lost out on potential profit.", color=0x23272A)
        e.set_footer(text="✦ TradeGG  ·  No action taken", icon_url=CONFIG["SERVER_ICON"])
        await interaction.response.edit_message(embed=e, view=None)

    async def on_timeout(self):
        e = discord.Embed(title="⏱️  Verification Timed Out", description="You didn't respond in time. Please try again.", color=0x23272A)
        e.set_footer(text="✦ TradeGG  ·  Timed out", icon_url=CONFIG["SERVER_ICON"])
        if self.message:
            try: await self.message.edit(embed=e, view=None)
            except: pass


# ─── TRADE TICKET PANEL ────────────────────────────────────────────────────────

class TradeTypeSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Small Trade",   description="0-10 USD",  emoji="💰"),
            discord.SelectOption(label="Big Trade",     description="10-20 USD",  emoji="💎"),
            discord.SelectOption(label="Massive Trade", description="20+ USD",      emoji="👑"),
        ]
        super().__init__(placeholder="Select trade size...", options=options, min_values=1, max_values=1, custom_id="trade_select")

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(TradeInfoModal(self.values[0]))

class TradeTypeView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TradeTypeSelect())

class TradeInfoModal(discord.ui.Modal, title="🎫 TradeGG — Trade Request"):
    def __init__(self, trade_type):
        super().__init__()
        self.trade_type = trade_type

    trading_with  = discord.ui.TextInput(label="Who are you trading with?",         placeholder="Enter their username...",                                             required=True,  style=discord.TextStyle.short)
    trade_details = discord.ui.TextInput(label="What is the trade? List the game and item/s.",                placeholder="Describe the trade details...",                                       required=True,  style=discord.TextStyle.paragraph)
    trade_value   = discord.ui.TextInput(label="Approximate Trade Value in USD.",           placeholder="e.g., 10 or 25",                                                   required=True,  style=discord.TextStyle.short)
    can_join_links= discord.ui.TextInput(label="Can you and your partner join links?",placeholder="Yes/No",                                                           required=True,  style=discord.TextStyle.short)
    roblox_users  = discord.ui.TextInput(label="If not, send both Roblox usernames",placeholder="User1, User2 (leave empty if you can join links)",                   required=False, style=discord.TextStyle.short)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id in blacklist:
            await interaction.response.send_message(f"{EMOJI_SCAM} 🚫 You are currently blacklisted from TradeGG.", ephemeral=True); return
        # Check for existing open ticket — also purge stale entries where the channel no longer exists
        stale_ids = [cid for cid, t in active_tickets.items() if t["owner"] == interaction.user.id and not interaction.guild.get_channel(cid)]
        for cid in stale_ids:
            del active_tickets[cid]
        if stale_ids:
            save_tickets_db()
        for cid, t in active_tickets.items():
            if t["owner"] == interaction.user.id:
                ch = interaction.guild.get_channel(cid)
                if ch:
                    await interaction.response.send_message(f"❌ You already have an open ticket! {ch.mention}", ephemeral=True); return

        guild = interaction.guild
        cat_id = {"Big Trade": "BIG_TRADE_CATEGORY_ID", "Massive Trade": "MASSIVE_TRADE_CATEGORY_ID"}.get(self.trade_type, "TICKET_CATEGORY_ID")
        category = guild.get_channel(CONFIG[cat_id])

        # Resolve ping role first so we can add it to channel overwrites
        ping_key  = {"Small Trade":"SMALL_TRADE_PING_ROLE_ID","Big Trade":"BIG_TRADE_PING_ROLE_ID","Massive Trade":"MASSIVE_TRADE_PING_ROLE_ID"}.get(self.trade_type)
        ping_role = guild.get_role(get_config(guild.id, ping_key)) if ping_key else None

        # Build overwrites: claim roles + ping role must all be able to see the channel
        # (if ping role can't see the channel, the @mention notification is suppressed by Discord)
        claim_roles = _get_claim_roles_for_type(guild, self.trade_type)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False, send_messages=False),
            interaction.user:   discord.PermissionOverwrite(view_channel=True,  send_messages=True, read_message_history=True),
        }
        for role in claim_roles:
            overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        if ping_role and ping_role not in claim_roles:
            overwrites[ping_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        # Admins always get access via guild permissions — no explicit overwrite needed

        ticket_channel = await guild.create_text_channel(name=f"🎫︱{interaction.user.name}", category=category, topic=f"⚡ TradeGG ✦ {self.trade_type}", overwrites=overwrites)
        value_raw = self.trade_value.value.strip()
        embed = discord.Embed(title=f"🎫  {self.trade_type}  ·  Middleman Request", description="> ⏳ A middleman will claim your ticket shortly\n> 📋 Have your trade details ready\n> 🔇 **Do not ping staff**", color=0x5865F2, timestamp=datetime.utcnow())
        embed.set_author(name=f"{interaction.user.display_name}  ·  {interaction.user.id}", icon_url=interaction.user.display_avatar.url)
        embed.set_thumbnail(url=CONFIG["SERVER_ICON"])
        embed.set_image(url=CONFIG["SERVER_BANNER"])
        embed.add_field(name="👤  Requested By",    value=interaction.user.mention,            inline=True)
        embed.add_field(name="🤝  Partner",    value=f"`{self.trading_with.value}`",      inline=True)
        embed.add_field(name="💰  Value",           value=f"`{value_raw}`",                    inline=True)
        embed.add_field(name="📦  Trade Details",   value=self.trade_details.value,            inline=False)
        embed.add_field(name="🔗  Can Join Links?", value=f"`{self.can_join_links.value}`",    inline=True)
        if self.roblox_users.value: embed.add_field(name="🎮  Roblox Users", value=f"`{self.roblox_users.value}`", inline=True)
        embed.add_field(name="​", value="⏳  **A middleman will claim your ticket shortly — sit tight!**", inline=False)
        embed.set_footer(text=f"✦ TradeGG  ·  Ticket ID: {ticket_channel.id}", icon_url=CONFIG["SERVER_ICON"])

        ping_text = f"{interaction.user.mention} {ping_role.mention}" if ping_role else interaction.user.mention
        ticket_msg = await ticket_channel.send(ping_text, embed=embed, view=TicketActionViewPersistent())

        active_tickets[ticket_channel.id] = {"owner": interaction.user.id, "claimed_by": None, "type": self.trade_type,
                                              "value": 0, "value_raw": value_raw, "created_at": datetime.utcnow(),
                                              "status": "open", "messages": [], "ticket_message_id": ticket_msg.id,
                                              "added_users": []}
        lc = bot.get_channel(CONFIG["LOG_CHANNEL_ID"])
        if lc:
            le = discord.Embed(title="🎫  New Trade Ticket ✦ TradeGG", color=0x5865F2, timestamp=datetime.utcnow())
            le.set_author(name=f"{interaction.user.display_name}  ·  {interaction.user.id}", icon_url=interaction.user.display_avatar.url)
            le.add_field(name="📍  Channel",        value=ticket_channel.mention,             inline=True)
            le.add_field(name="👤  Creator",     value=interaction.user.mention,           inline=True)
            le.add_field(name="📦  Trade Type",     value=f"`{self.trade_type}`",              inline=True)
            le.add_field(name="🤝  Partner",   value=f"`{self.trading_with.value}`",     inline=True)
            le.add_field(name="💰  Value",    value=f"`{value_raw}`",                   inline=True)
            le.add_field(name="🔗  Can Join Links", value=f"`{self.can_join_links.value}`",   inline=True)
            if self.roblox_users.value: le.add_field(name="🎮  Roblox Users", value=f"`{self.roblox_users.value}`", inline=False)
            le.set_thumbnail(url=interaction.user.display_avatar.url)
            le.set_footer(text=f"✦ TradeGG  ·  User ID: {interaction.user.id}", icon_url=CONFIG["SERVER_ICON"])
            await lc.send(embed=le)
        save_tickets_db()
        await interaction.response.send_message(f"✅ Ticket created! Head to {ticket_channel.mention} and wait for a middleman to claim it.", ephemeral=True)


# ─── SUPPORT PANEL ─────────────────────────────────────────────────────────────

class SupportIssueSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="General Question", description="I have a question about the server",   emoji="❓"),
            discord.SelectOption(label="Report a Scammer", description="Someone tried to or did scam me",             emoji="🚨"),
            discord.SelectOption(label="Appeal / Unban",   description="I want to appeal an unfair ban or punishment", emoji="⚖️"),
            discord.SelectOption(label="Staff Report",     description="I want to report a staff member",      emoji="📋"),
            discord.SelectOption(label="Trade Issue",      description="Problem with a trade or middleman",    emoji="💸"),
            discord.SelectOption(label="Other",            description="Something else not listed above",      emoji="📩"),
        ]
        super().__init__(placeholder="📂 Select the reason for your ticket...", options=options, min_values=1, max_values=1, custom_id="support_issue_select")

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(SupportDetailModal(self.values[0]))

class SupportPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(SupportIssueSelect())

class SupportDetailModal(discord.ui.Modal, title="🎟️ TradeGG — Support Request"):
    def __init__(self, issue_type: str):
        super().__init__()
        self.issue_type = issue_type

    reporting   = discord.ui.TextInput(label="Who are you reporting? (if applicable)", placeholder="Username, user ID, or N/A...", required=False, style=discord.TextStyle.short,     max_length=200)
    description = discord.ui.TextInput(label="Describe your issue in detail",           placeholder="Please provide as much information as possible...", required=True,  style=discord.TextStyle.paragraph, max_length=1000)
    evidence    = discord.ui.TextInput(label="Evidence / Links (optional)",             placeholder="Any screenshots, user IDs, or links...",           required=False, style=discord.TextStyle.paragraph, max_length=500)

    async def on_submit(self, interaction: discord.Interaction):
        stale_ids = [cid for cid, t in active_support_tickets.items() if t["owner"] == interaction.user.id and not interaction.guild.get_channel(cid)]
        for cid in stale_ids:
            del active_support_tickets[cid]
        if stale_ids:
            save_tickets_db()
        for cid, t in active_support_tickets.items():
            if t["owner"] == interaction.user.id:
                ch = interaction.guild.get_channel(cid)
                if ch:
                    await interaction.response.send_message(f"❌ You already have an open support ticket! {ch.mention}", ephemeral=True); return

        guild     = interaction.guild
        category  = guild.get_channel(CONFIG["SUPPORT_CATEGORY_ID"])
        ping_role = guild.get_role(get_config(guild.id, "SUPPORT_PING_ROLE_ID"))
        overwrites= {guild.default_role: discord.PermissionOverwrite(view_channel=False, send_messages=False),
                     interaction.user:   discord.PermissionOverwrite(view_channel=True,  send_messages=True, read_message_history=True)}
        for key in ("MIDDLEMAN_ROLE_ID","LEAD_COORD_ROLE_ID","TRUSTED_TRADER_ROLE_ID","SUPPORT_PING_ROLE_ID"):
            role = guild.get_role(CONFIG[key])
            if role: overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        support_channel = await guild.create_text_channel(name=f"🎟︱{interaction.user.name}", category=category, topic=f"🎟️ TradeGG ✦ {self.issue_type}", overwrites=overwrites)
        issue_emoji = {"General Question":"❓","Report a Scammer":EMOJI_SCAM,"Appeal / Unban":"⚖️","Staff Report":"📋","Trade Issue":"💸","Other":"📩"}.get(self.issue_type,"📩")

        embed = discord.Embed(title=f"{issue_emoji}  {self.issue_type}  ·  Support Ticket",
                              description=f"> 👋 Hey {interaction.user.mention}, our support team will be with you shortly!\n> ⏳ Please be patient — **do not ping staff**\n> 🎟️ Any staff member can claim this ticket.",
                              color=0x5865F2, timestamp=datetime.utcnow())
        embed.set_author(name=f"{interaction.user.display_name}  ·  {interaction.user.id}", icon_url=interaction.user.display_avatar.url)
        embed.set_thumbnail(url=CONFIG["SERVER_ICON"])
        embed.set_image(url=CONFIG["SERVER_BANNER"])
        embed.add_field(name="👤  Opened By",   value=interaction.user.mention,            inline=True)
        embed.add_field(name="📂  Category",    value=f"`{self.issue_type}`",               inline=True)
        embed.add_field(name="🎭  Status",      value="🟡  Waiting for staf",             inline=True)
        embed.add_field(name="📝  Description", value=self.description.value,              inline=False)
        if self.reporting.value: embed.add_field(name="🎯  Reporting", value=f"`{self.reporting.value}`", inline=True)
        if self.evidence.value:  embed.add_field(name="🔗  Evidence",  value=self.evidence.value,         inline=True)
        embed.add_field(name="​", value="⏳  **A staff member will claim this ticket shortly — please be patient.**", inline=False)
        embed.set_footer(text=f"✦ TradeGG  ·  Support ID: {support_channel.id}", icon_url=CONFIG["SERVER_ICON"])

        ping_text = f"{interaction.user.mention} {ping_role.mention}" if ping_role else interaction.user.mention
        await support_channel.send(ping_text, embed=embed, view=SupportActionViewPersistent())

        active_support_tickets[support_channel.id] = {"owner": interaction.user.id, "claimed_by": None, "issue": self.issue_type, "created_at": datetime.utcnow()}

        lc = bot.get_channel(CONFIG["SUPPORT_LOG_CHANNEL_ID"])
        if lc:
            le = discord.Embed(title="🎟️  New Support Ticket ✦ TradeGG", color=0x5865F2, timestamp=datetime.utcnow())
            le.set_author(name=f"{interaction.user.display_name}  ·  {interaction.user.id}", icon_url=interaction.user.display_avatar.url)
            le.add_field(name="📍  Channel",   value=support_channel.mention,  inline=True)
            le.add_field(name="👤  Opened By", value=interaction.user.mention, inline=True)
            le.add_field(name="📂  Category",  value=f"`{self.issue_type}`",   inline=True)
            le.set_thumbnail(url=interaction.user.display_avatar.url)
            le.set_footer(text=f"✦ TradeGG  ·  User ID: {interaction.user.id}", icon_url=CONFIG["SERVER_ICON"])
            await lc.send(embed=le)

        save_tickets_db()
        await interaction.response.send_message(f"✅ Your support ticket has been created! Head to {support_channel.mention}", ephemeral=True)


class SupportCloseModal(discord.ui.Modal, title="Close Support Ticket"):
    def __init__(self, channel_id: int):
        super().__init__()
        self.channel_id = channel_id

    close_reason = discord.ui.TextInput(label="Reason for closing", placeholder="e.g. Issue resolved, No response, Duplicate ticket...", required=True, max_length=500, style=discord.TextStyle.paragraph)

    async def on_submit(self, interaction: discord.Interaction):
        if self.channel_id not in active_support_tickets:
            await interaction.response.send_message("❌ Ticket no longer valid!", ephemeral=True); return
        t = active_support_tickets[self.channel_id]
        await interaction.response.send_message(f"🔒  Closing ticket in **5 seconds**...\n> **Reason:** {self.close_reason.value}")
        messages = []
        async for msg in interaction.channel.history(limit=None, oldest_first=True): messages.append(msg)
        owner_m   = interaction.guild.get_member(t["owner"])
        claimer_m = interaction.guild.get_member(t["claimed_by"]) if t["claimed_by"] else None
        lines = [f"Support Transcript — #{interaction.channel.name}",
                 f"Opener    : {owner_m.name if owner_m else t['owner']}",
                 f"Claimed By: {claimer_m.name if claimer_m else 'Unclaimed'}",
                 f"Closed By : {interaction.user.name}",
                 f"Category  : {t['issue']}",
                 f"Close Reason: {self.close_reason.value}",
                 f"Closed At : {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC", "", "─"*60, ""]
        for msg in messages: lines.append(f"[{msg.created_at.strftime('%H:%M:%S')}] {msg.author.name}: {msg.content or '[embed/attachment]'}")
        lines += ["", "─"*60, "⚡ Powered by TradeGG — Trading & MM Server"]
        file_obj = discord.File(fp=io.BytesIO("\n".join(lines).encode("utf-8")), filename=f"support-{interaction.channel.id}.txt")
        lc = interaction.client.get_channel(CONFIG["SUPPORT_LOG_CHANNEL_ID"])
        if lc:
            le = discord.Embed(title="🔒  Support Ticket Closed ✦ TradeGG", color=0xED4245, timestamp=datetime.utcnow())
            le.set_author(name=f"Closed by {interaction.user.display_name}", icon_url=interaction.user.display_avatar.url)
            le.add_field(name="📍  Channel",      value=f"`{interaction.channel.name}`",               inline=True)
            le.add_field(name="👤  Opened By",    value=owner_m.mention   if owner_m   else "`Unknown`", inline=True)
            le.add_field(name="🔒  Closed By",    value=interaction.user.mention,                      inline=True)
            le.add_field(name="✋  Claimed By",   value=claimer_m.mention if claimer_m else "`Unclaimed`", inline=True)
            le.add_field(name="📂  Category",     value=f"`{t['issue']}`",                             inline=True)
            le.add_field(name="💬  Messages",     value=f"`{len(messages)}`",                          inline=True)
            le.add_field(name="📝  Close Reason", value=self.close_reason.value,                      inline=False)
            le.set_footer(text=f"✦ TradeGG  ·  Support ID: {interaction.channel.id}", icon_url=CONFIG["SERVER_ICON"])
            await lc.send(embed=le, file=file_obj)
        await asyncio.sleep(5)
        if self.channel_id in active_support_tickets: del active_support_tickets[self.channel_id]
        save_tickets_db()
        await interaction.channel.delete()


# ─── INDEX TYPES & PANEL ───────────────────────────────────────────────────────

INDEX_TYPES = {
    "Rainbow":     {"emoji":"🌈","description":"Rainbow base",     "color":0xFF6B6B},
    "Candy":       {"emoji":"🍬","description":"Candy base",       "color":0xFF69B4},
    "Radioactive": {"emoji":"☢️", "description":"Radioactive base","color":0x39FF14},
    "Yinyang":     {"emoji":"☯️", "description":"Yinyang base",   "color":0x2C2C2C},
    "Galaxy":      {"emoji":"🌌","description":"Galaxy base",      "color":0x6A0DAD},
    "Gold":        {"emoji":"🏆","description":"Gold base",        "color":0xFFD700},
    "Diamond":     {"emoji":"💎","description":"Diamond base",     "color":0xB9F2FF},
}

class IndexTypeSelect(discord.ui.Select):
    def __init__(self):
        options = [discord.SelectOption(label=name, description=info["description"], emoji=info["emoji"]) for name, info in INDEX_TYPES.items()]
        super().__init__(placeholder="💎 Select an index type...", options=options, min_values=1, max_values=1, custom_id="index_type_select")

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(IndexDetailModal(self.values[0]))

class IndexPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(IndexTypeSelect())


# ─── INDEX DETAIL MODAL ────────────────────────────────────────────────────────

class IndexDetailModal(discord.ui.Modal, title="💎 Index Service Request"):
    def __init__(self, index_type: str):
        super().__init__()
        self.index_type = index_type

    roblox_user = discord.ui.TextInput(
        label="Your Roblox Username",
        placeholder="e.g., Builderman",
        required=True,
        style=discord.TextStyle.short,
        max_length=100
    )
    payment = discord.ui.TextInput(
        label="What is the payment you are giving?",
        placeholder="e.g., 500M Robux, Limited item, in-game currency...",
        required=True,
        style=discord.TextStyle.short,
        max_length=200
    )
    collat = discord.ui.TextInput(
        label="What can you give as collat?",
        placeholder="e.g., Another item, Robux amount, a limited...",
        required=True,
        style=discord.TextStyle.short,
        max_length=200
    )
    details = discord.ui.TextInput(
        label="Additional Details (optional)",
        placeholder="Any extra info, special requests, or notes...",
        required=False,
        style=discord.TextStyle.paragraph,
        max_length=500
    )

    async def on_submit(self, interaction: discord.Interaction):
        stale_ids = [cid for cid, t in active_index_tickets.items() if t["owner"] == interaction.user.id and not interaction.guild.get_channel(cid)]
        for cid in stale_ids:
            del active_index_tickets[cid]
        if stale_ids:
            save_tickets_db()
        for cid, t in active_index_tickets.items():
            if t["owner"] == interaction.user.id:
                ch = interaction.guild.get_channel(cid)
                if ch:
                    await interaction.response.send_message(
                        f"❌ You already have an open index ticket! {ch.mention}",
                        ephemeral=True
                    )
                    return

        guild     = interaction.guild
        info      = INDEX_TYPES[self.index_type]
        category  = guild.get_channel(CONFIG["INDEX_CATEGORY_ID"])
        ping_role = guild.get_role(get_config(guild.id, "INDEX_PING_ROLE_ID"))

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False, send_messages=False),
            interaction.user:   discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True)
        }
        for key in ("MIDDLEMAN_ROLE_ID", "LEAD_COORD_ROLE_ID", "TRUSTED_TRADER_ROLE_ID"):
            role = guild.get_role(CONFIG[key])
            if role:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        if ping_role:
            overwrites[ping_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        index_channel = await guild.create_text_channel(
            name=f"{info['emoji']}︱{interaction.user.name}",
            category=category,
            topic=f"〔{info['emoji']} {self.index_type}〕 Opened by {interaction.user.name} • Waiting for staf",
            overwrites=overwrites
        )

        # ── Main ticket embed ──────────────────────────────────────────────────
        created_ts = int(interaction.created_at.timestamp())

        embed = discord.Embed(
            title=f"{info['emoji']}  {self.index_type} Index Request",
            description=(
                f"{interaction.user.mention} — your request has been received!\n"
                f"A staff member will be with you shortly. Please **do not ping** staff.\n"
            ),
            color=info["color"],
            timestamp=interaction.created_at
        )
        embed.set_author(
            name=f"Index Request  ·  {interaction.user.display_name}",
            icon_url=interaction.user.display_avatar.url
        )
        embed.set_thumbnail(url=CONFIG["SERVER_ICON"])

        # Row 1 — who + what
        embed.add_field(
            name="👤  Client",
            value=f"{interaction.user.mention}\n`{interaction.user.display_name}`",
            inline=True
        )
        embed.add_field(
            name="🎮  Roblox",
            value=f"`{self.roblox_user.value}`",
            inline=True
        )
        embed.add_field(
            name="💎  Index Type",
            value=f"{info['emoji']} **{self.index_type}**\n*{info['description']}*",
            inline=True
        )

        # Row 2 — deal terms
        embed.add_field(
            name="💳  Payment",
            value=f"```\n{self.payment.value}\n```",
            inline=True
        )
        embed.add_field(
            name="🔐  Collateral",
            value=f"```\n{self.collat.value}\n```",
            inline=True
        )
        embed.add_field(name="\u200b", value="\u200b", inline=True)

        # Notes if provided
        if self.details.value:
            embed.add_field(
                name="📝  Notes",
                value=f"> {self.details.value}",
                inline=False
            )

        # Status row
        embed.add_field(
            name="\u200b",
            value=(
                f"🟡 **Awaiting Staff**  ·  "
                f"Opened <t:{created_ts}:R>  ·  <t:{created_ts}:F>\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
            ),
            inline=False
        )

        embed.set_footer(
            text=f"✦ TradeGG  ·  Index Service  ·  ID: {index_channel.id}",
            icon_url=CONFIG["SERVER_ICON"]
        )

        ping_text = f"{interaction.user.mention} {ping_role.mention}" if ping_role else interaction.user.mention
        await index_channel.send(ping_text, embed=embed, view=IndexActionViewPersistent())

        # ── Store ticket ───────────────────────────────────────────────────────
        active_index_tickets[index_channel.id] = {
            "owner":      interaction.user.id,
            "claimed_by": None,
            "index_type": self.index_type,
            "payment":    self.payment.value,
            "collat":     self.collat.value,
            "created_at": interaction.created_at
        }

        # ── Log embed ─────────────────────────────────────────────────────────
        lc = bot.get_channel(CONFIG["INDEX_LOG_CHANNEL_ID"])
        if lc:
            le = discord.Embed(
                title="📥  New Index Ticket ✦ TradeGG",
                description=(
                    f"{interaction.user.mention} opened a **{self.index_type}** index ticket.\n"
                    f"{index_channel.mention}"
                ),
                color=info["color"],
                timestamp=interaction.created_at
            )
            le.set_author(
                name=f"{interaction.user.display_name}  ·  {interaction.user.id}",
                icon_url=interaction.user.display_avatar.url
            )
            le.add_field(name="💎  Index Type",  value=f"{info['emoji']} {self.index_type}", inline=True)
            le.add_field(name="🎮  Roblox",      value=f"`{self.roblox_user.value}`",          inline=True)
            le.add_field(name="🕐  Opened",       value=f"<t:{created_ts}:F>",                 inline=True)
            le.add_field(name="💳  Payment",      value=f"`{self.payment.value}`",              inline=True)
            le.add_field(name="🔐  Collateral",   value=f"`{self.collat.value}`",               inline=True)
            le.add_field(name="📊  Status",       value="🟡 Awaiting Staf",                   inline=True)
            if self.details.value:
                le.add_field(name="📝  Notes", value=self.details.value, inline=False)
            le.set_thumbnail(url=interaction.user.display_avatar.url)
            le.set_footer(text=f"✦ TradeGG  ·  Index ID: {index_channel.id}", icon_url=CONFIG["SERVER_ICON"])
            await lc.send(embed=le)

        save_tickets_db()
        await interaction.response.send_message(
            f"✅ Your **{self.index_type}** index ticket has been created!\n> Head to {index_channel.mention} — staff will be with you shortly.",
            ephemeral=True
        )


# ─── PERSISTENT VIEWS ──────────────────────────────────────────────────────────

class TicketActionViewPersistent(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Claim Ticket", style=discord.ButtonStyle.green, custom_id="claim_ticket", emoji="✋")
    async def claim_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.channel.id not in active_tickets:
            await interaction.response.send_message("❌ Ticket not found in database!", ephemeral=True); return
        ticket = active_tickets[interaction.channel.id]
        if ticket["claimed_by"]:
            claimer = interaction.guild.get_member(ticket["claimed_by"])
            await interaction.response.send_message(f"❌ Already claimed by {claimer.mention if claimer else 'someone'}!", ephemeral=True); return
        if interaction.user.id == ticket["owner"]:
            await interaction.response.send_message("❌ You cannot claim your own ticket!", ephemeral=True); return

        # Check claim permission via ROLE_PERMISSIONS_V2
        claim_perm_key = {"Small Trade": "claim_small", "Big Trade": "claim_big", "Massive Trade": "claim_massive"}.get(ticket["type"])
        if not interaction.user.guild_permissions.administrator:
            if claim_perm_key and not _member_has_perm(interaction.user, claim_perm_key):
                # Fallback to legacy CONFIG roles
                legacy_key = {"Small Trade":"SMALL_TRADE_CLAIM_ROLE_ID","Big Trade":"BIG_TRADE_CLAIM_ROLE_ID","Massive Trade":"MASSIVE_TRADE_CLAIM_ROLE_ID"}.get(ticket["type"])
                legacy_role = interaction.guild.get_role(CONFIG.get(legacy_key)) if legacy_key else None
                if not legacy_role or legacy_role not in interaction.user.roles:
                    await interaction.response.send_message(f"❌ You don't have permission to claim **{ticket['type']}** tickets!", ephemeral=True); return

        ticket["claimed_by"] = interaction.user.id

        # ── Lock down the channel: only owner, claimer, added users, and admins ──
        guild = interaction.guild
        owner = guild.get_member(ticket["owner"])
        added_users = ticket.get("added_users", [])

        # First, deny everyone with a role overwrite (remove all claim-role access)
        perms_v2 = guild_configs.get(guild.id, {}).get("ROLE_PERMISSIONS_V2", {})
        role_ids_map = guild_configs.get(guild.id, {}).get("ROLE_IDS", {})
        all_claim_keys = {"claim_small", "claim_big", "claim_massive"}
        for rname, rperms in perms_v2.items():
            if any(k in rperms for k in all_claim_keys):
                rid  = role_ids_map.get(rname)
                role = guild.get_role(rid) if rid else None
                if role:
                    try:
                        await interaction.channel.set_permissions(role, view_channel=False, send_messages=False)
                    except Exception:
                        pass
        # Legacy fallback
        for key in ("MIDDLEMAN_ROLE_ID","LEAD_COORD_ROLE_ID","TRUSTED_TRADER_ROLE_ID"):
            role = guild.get_role(CONFIG.get(key))
            if role:
                try:
                    await interaction.channel.set_permissions(role, view_channel=False, send_messages=False)
                except Exception:
                    pass

        # Grant access to claimer
        await interaction.channel.set_permissions(interaction.user, view_channel=True, send_messages=True, read_message_history=True)
        # Ensure owner still has access (send_messages stays True until ticket complete)
        if owner:
            await interaction.channel.set_permissions(owner, view_channel=True, send_messages=True, read_message_history=True)
        # Ensure added users still have access
        for uid in added_users:
            m = guild.get_member(uid)
            if m:
                await interaction.channel.set_permissions(m, view_channel=True, send_messages=True, read_message_history=True)

        for item in self.children:
            if item.custom_id == "claim_ticket":   item.disabled = True;  item.label = "✅ Claimed"
            if item.custom_id == "unclaim_ticket": item.disabled = False
        await interaction.message.edit(view=self)
        e = discord.Embed(title=f"{EMOJI_VOUCH}  Ticket Claimed", description=f"Claimed by {interaction.user.mention}", color=0x57F287, timestamp=datetime.utcnow())
        e.set_author(name=interaction.user.display_name, icon_url=interaction.user.display_avatar.url)
        e.set_footer(text="✦ TradeGG  ·  Ticket locked to this middleman", icon_url=CONFIG["SERVER_ICON"])
        await interaction.response.send_message(embed=e)
        save_tickets_db()

    @discord.ui.button(label="Unclaim", style=discord.ButtonStyle.grey, custom_id="unclaim_ticket", emoji="🔓", disabled=True)
    async def unclaim_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.channel.id not in active_tickets:
            await interaction.response.send_message("❌ Ticket not found in database!", ephemeral=True); return
        ticket = active_tickets[interaction.channel.id]
        if ticket["claimed_by"] is None:
            await interaction.response.send_message("❌ This ticket is not claimed!", ephemeral=True); return
        if ticket["claimed_by"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
            claimer = interaction.guild.get_member(ticket["claimed_by"])
            await interaction.response.send_message(f"❌ Only {claimer.mention if claimer else 'the claimer'} can unclaim this ticket!", ephemeral=True); return

        old_claimer_id = ticket["claimed_by"]
        ticket["claimed_by"] = None
        guild = interaction.guild

        # Remove old claimer's individual overwrite
        old_claimer = guild.get_member(old_claimer_id)
        if old_claimer:
            await interaction.channel.set_permissions(old_claimer, overwrite=None)

        # Restore view access to all roles that can claim this ticket type
        claim_roles = _get_claim_roles_for_type(guild, ticket["type"])
        for role in claim_roles:
            await interaction.channel.set_permissions(role, view_channel=True, send_messages=True, read_message_history=True)

        for item in self.children:
            if item.custom_id == "claim_ticket":   item.disabled = False; item.label = "Claim Ticket"
            if item.custom_id == "unclaim_ticket": item.disabled = True
        await interaction.message.edit(view=self)
        e = discord.Embed(title="🔓  Ticket Unclaimed ✦ Now Open", description=f"{interaction.user.mention} has unclaimed this ticket. Any eligible staff can now claim it.", color=0x23272A, timestamp=datetime.utcnow())
        e.set_footer(text="✦ TradeGG  ·  Open for claiming again", icon_url=CONFIG["SERVER_ICON"])
        await interaction.response.send_message(embed=e)
        save_tickets_db()

    @discord.ui.button(label="Close Ticket", style=discord.ButtonStyle.red, custom_id="close_ticket", emoji="🔒")
    async def close_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.channel.id not in active_tickets:
            await interaction.response.send_message("❌ Ticket not found in database!", ephemeral=True); return
        ticket = active_tickets[interaction.channel.id]
        if not interaction.user.guild_permissions.administrator and ticket["claimed_by"] != interaction.user.id and ticket["claimed_by"] is not None:
            claimer = interaction.guild.get_member(ticket["claimed_by"])
            await interaction.response.send_message(f"❌ Only {claimer.mention if claimer else 'the assigned middleman'} can close this ticket!", ephemeral=True); return
        confirm_embed = discord.Embed(title="🔒  Close Ticket? ✦ Confirm", description="Are you sure you want to close this ticket?\nThe transcript will be saved automatically.", color=0xED4245)
        confirm_embed.set_footer(text="✦ TradeGG  ·  Expires in 30 seconds", icon_url=CONFIG["SERVER_ICON"])
        view = make_mm_confirm_view(interaction.channel, interaction.user.id)
        await interaction.response.send_message(embed=confirm_embed, view=view, ephemeral=True)


class SupportActionViewPersistent(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Claim", style=discord.ButtonStyle.green, custom_id="support_claim", emoji="✋")
    async def claim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.channel.id not in active_support_tickets:
            await interaction.response.send_message("❌ Ticket not found in database!", ephemeral=True); return
        t = active_support_tickets[interaction.channel.id]
        if t["claimed_by"]:
            claimer = interaction.guild.get_member(t["claimed_by"])
            await interaction.response.send_message(f"❌ Already claimed by {claimer.mention if claimer else 'someone'}!", ephemeral=True); return
        if interaction.user.id == t["owner"]:
            await interaction.response.send_message("❌ You cannot claim your own ticket!", ephemeral=True); return
        if not is_staff(interaction.user):
            await interaction.response.send_message("❌ Only staff can claim support tickets!", ephemeral=True); return
        t["claimed_by"] = interaction.user.id
        for item in self.children:
            if item.custom_id == "support_claim":   item.disabled = True;  item.label = "✅ Claimed"
            if item.custom_id == "support_unclaim": item.disabled = False
        await interaction.message.edit(view=self)
        e = discord.Embed(title=f"{EMOJI_VOUCH}  Support Ticket Claimed", description=f"Claimed by {interaction.user.mention}", color=0x57F287, timestamp=datetime.utcnow())
        e.set_author(name=interaction.user.display_name, icon_url=interaction.user.display_avatar.url)
        e.set_footer(text="✦ TradeGG  ·  Support ticket is now active", icon_url=CONFIG["SERVER_ICON"])
        await interaction.response.send_message(embed=e)
        lc = interaction.client.get_channel(CONFIG["SUPPORT_LOG_CHANNEL_ID"])
        if lc:
            owner_m = interaction.guild.get_member(t["owner"])
            le = discord.Embed(title="✋  Support Ticket Claimed ✦ TradeGG", color=0x57F287, timestamp=datetime.utcnow())
            le.set_author(name=f"Claimed by {interaction.user.display_name}", icon_url=interaction.user.display_avatar.url)
            le.add_field(name="📍  Channel",   value=interaction.channel.mention,                inline=True)
            le.add_field(name="✋  Claimed By", value=interaction.user.mention,                  inline=True)
            le.add_field(name="👤  Opener",    value=owner_m.mention if owner_m else "`Unknown`", inline=True)
            le.add_field(name="📂  Category",  value=f"`{t['issue']}`",                          inline=True)
            le.set_thumbnail(url=interaction.user.display_avatar.url)
            le.set_footer(text=f"✦ TradeGG  ·  Support ID: {interaction.channel.id}", icon_url=CONFIG["SERVER_ICON"])
            await lc.send(embed=le)
        save_tickets_db()

    @discord.ui.button(label="Unclaim", style=discord.ButtonStyle.grey, custom_id="support_unclaim", emoji="🔓", disabled=True)
    async def unclaim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.channel.id not in active_support_tickets:
            await interaction.response.send_message("❌ Ticket not found in database!", ephemeral=True); return
        t = active_support_tickets[interaction.channel.id]
        if t["claimed_by"] is None:
            await interaction.response.send_message("❌ This ticket is not claimed!", ephemeral=True); return
        if interaction.user.id != t["claimed_by"] and not interaction.user.guild_permissions.administrator:
            claimer = interaction.guild.get_member(t["claimed_by"])
            await interaction.response.send_message(f"❌ Only {claimer.mention if claimer else 'the claimer'} can unclaim!", ephemeral=True); return
        t["claimed_by"] = None
        for item in self.children:
            if item.custom_id == "support_claim":   item.disabled = False; item.label = "Claim"
            if item.custom_id == "support_unclaim": item.disabled = True
        await interaction.message.edit(view=self)
        e = discord.Embed(title="🔓  Ticket Unclaimed ✦ Now Open", description=f"{interaction.user.mention} unclaimed this ticket.", color=0x23272A, timestamp=datetime.utcnow())
        e.set_footer(text="✦ TradeGG  ·  Open for claiming again", icon_url=CONFIG["SERVER_ICON"])
        await interaction.response.send_message(embed=e)
        save_tickets_db()

    @discord.ui.button(label="Close", style=discord.ButtonStyle.red, custom_id="support_close", emoji="🔒")
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.channel.id not in active_support_tickets:
            await interaction.response.send_message("❌ Ticket not found in database!", ephemeral=True); return
        t = active_support_tickets[interaction.channel.id]
        if not interaction.user.guild_permissions.administrator and t["claimed_by"] != interaction.user.id and t["claimed_by"] is not None:
            await interaction.response.send_message("❌ Only the staff who claimed this ticket can close it!", ephemeral=True); return
        await interaction.response.send_modal(SupportCloseModal(interaction.channel.id))


class IndexActionViewPersistent(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Claim", style=discord.ButtonStyle.green, custom_id="index_claim", emoji="✋")
    async def claim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.channel.id not in active_index_tickets:
            await interaction.response.send_message("❌ Ticket not found in database!", ephemeral=True); return
        t = active_index_tickets[interaction.channel.id]
        if t["claimed_by"]:
            claimer = interaction.guild.get_member(t["claimed_by"])
            await interaction.response.send_message(f"❌ Already claimed by {claimer.mention if claimer else 'someone'}!", ephemeral=True); return
        if interaction.user.id == t["owner"]:
            await interaction.response.send_message("❌ You cannot claim your own ticket!", ephemeral=True); return
        supreme_role = interaction.guild.get_role(CONFIG["SUPREME_ROLE_ID"])
        if not interaction.user.guild_permissions.administrator and (not supreme_role or supreme_role not in interaction.user.roles):
            await interaction.response.send_message("❌ Only **OG Middleman** staff can claim index tickets!", ephemeral=True); return
        t["claimed_by"] = interaction.user.id
        t["status"] = "in_progress"
        for item in self.children:
            if item.custom_id == "index_claim":    item.disabled = True;  item.label = "✅ Claimed"
            if item.custom_id == "index_unclaim":  item.disabled = False
            if item.custom_id == "index_complete": item.disabled = False
        await interaction.message.edit(view=self)

        info = INDEX_TYPES.get(t["index_type"], {"emoji": "💎", "description": "Base"})
        claimed_ts = int(interaction.created_at.timestamp())
        owner_m = interaction.guild.get_member(t["owner"])

        try:
            await interaction.channel.edit(
                topic=f"〔{info['emoji']} {t['index_type']}〕 🟠 In Pending — {interaction.user.display_name}"
            )
        except Exception:
            pass

        e = discord.Embed(
            title="✅  Ticket Claimed",
            description=(
                (
                f"{owner_m.mention if owner_m else '**Client**'}, your ticket has been claimed by {interaction.user.mention}.\n"
                f"Please have your **payment** and **collateral** ready to go."
            )
            ),
            color=0x2ECC71,
            timestamp=interaction.created_at
        )
        e.add_field(name="👮  Staf",  value=f"{interaction.user.mention}\n`{interaction.user.display_name}`", inline=True)
        e.add_field(name="👤  Client", value=f"{owner_m.mention if owner_m else '?'}",                         inline=True)
        e.add_field(name="💎  Index",  value=f"{info['emoji']} **{t['index_type']}**",                         inline=True)
        e.add_field(
            name="\u200b",
            value=f"🟠 **In Pending**  ·  Claimed <t:{claimed_ts}:R>",
            inline=False
        )
        e.set_thumbnail(url=interaction.user.display_avatar.url)
        e.set_footer(text=f"✦ TradeGG  ·  Index Service  ·  ID: {interaction.channel.id}", icon_url=CONFIG["SERVER_ICON"])
        await interaction.response.send_message(embed=e)

        lc = interaction.client.get_channel(CONFIG["INDEX_LOG_CHANNEL_ID"])
        if lc:
            le = discord.Embed(
                title="✋  Index Ticket Claimed ✦ TradeGG",
                description=f"{interaction.user.mention} claimed {interaction.channel.mention}",
                color=0x2ECC71,
                timestamp=interaction.created_at
            )
            le.set_author(
                name=f"Claimed by {interaction.user.display_name}  ·  {interaction.user.id}",
                icon_url=interaction.user.display_avatar.url
            )
            le.add_field(name="💎  Index Type", value=f"{info['emoji']} {t['index_type']}",      inline=True)
            le.add_field(name="👤  Client",     value=owner_m.mention if owner_m else "Unknown", inline=True)
            le.add_field(name="🕐  Claimed",    value=f"<t:{claimed_ts}:F>",                     inline=True)
            le.add_field(name="📊  Status",     value="🟠 In Pending",                           inline=True)
            le.set_thumbnail(url=interaction.user.display_avatar.url)
            le.set_footer(text=f"✦ TradeGG  ·  Index ID: {interaction.channel.id}", icon_url=CONFIG["SERVER_ICON"])
            await lc.send(embed=le)
        save_tickets_db()

    @discord.ui.button(label="Unclaim", style=discord.ButtonStyle.grey, custom_id="index_unclaim", emoji="🔓", disabled=True)
    async def unclaim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.channel.id not in active_index_tickets:
            await interaction.response.send_message("❌ Ticket not found in database!", ephemeral=True); return
        t = active_index_tickets[interaction.channel.id]
        if t["claimed_by"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ You didn't claim this ticket!", ephemeral=True); return
        t["claimed_by"] = None
        t["status"] = "open"
        for item in self.children:
            if item.custom_id == "index_claim":    item.disabled = False; item.label = "Claim"
            if item.custom_id == "index_unclaim":  item.disabled = True
            if item.custom_id == "index_complete": item.disabled = True
        await interaction.message.edit(view=self)
        info = INDEX_TYPES.get(t["index_type"], {"emoji": "💎", "description": "Base"})
        try:
            await interaction.channel.edit(
                topic=f"〔{info['emoji']} {t['index_type']}〕 🟡 Waiting for staf"
            )
        except Exception:
            pass
        unclaim_ts = int(interaction.created_at.timestamp())
        e = discord.Embed(
            title="🔓  Ticket Unclaimed ✦ Now Open",
            description=(
                f"{interaction.user.mention} has released this ticket.\n"
                f"Any **OG Middleman** staff member can claim it using the button below."
            ),
            color=0xE67E22,
            timestamp=interaction.created_at
        )
        e.add_field(name="💎  Index", value=f"{info['emoji']} {t['index_type']}", inline=True)
        e.add_field(name="\u200b",   value=f"🟡 **Awaiting Staff**  ·  Unclaimed <t:{unclaim_ts}:R>", inline=False)
        e.set_footer(text=f"✦ TradeGG  ·  Index Service  ·  ID: {interaction.channel.id}", icon_url=CONFIG["SERVER_ICON"])
        await interaction.response.send_message(embed=e)
        save_tickets_db()

    @discord.ui.button(label="Complete", style=discord.ButtonStyle.blurple, custom_id="index_complete", emoji="🏁", disabled=True)
    async def complete_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.channel.id not in active_index_tickets:
            await interaction.response.send_message("❌ Ticket not found in database!", ephemeral=True); return
        t = active_index_tickets[interaction.channel.id]
        supreme_role = interaction.guild.get_role(CONFIG["SUPREME_ROLE_ID"])
        has_supreme  = supreme_role in interaction.user.roles if supreme_role else False
        if not has_supreme and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Only **OG Middleman** staff can mark index tickets as complete!", ephemeral=True); return
        if t.get("status") == "completed":
            await interaction.response.send_message("❌ This ticket is already marked as complete!", ephemeral=True); return
        t["status"] = "completed"
        t["completed_by"] = interaction.user.id
        for item in self.children:
            if item.custom_id == "index_complete": item.disabled = True; item.label = "🏁 Completed"
            if item.custom_id == "index_unclaim":  item.disabled = True
            if item.custom_id == "index_claim":    item.disabled = True
        await interaction.message.edit(view=self)

        info      = INDEX_TYPES.get(t["index_type"], {"emoji": "💎", "description": "Base"})
        owner_m   = interaction.guild.get_member(t["owner"])
        claimer_m = interaction.guild.get_member(t["claimed_by"]) if t["claimed_by"] else None
        complete_ts = int(interaction.created_at.timestamp())

        try:
            await interaction.channel.edit(
                topic=f"〔{info['emoji']} {t['index_type']}〕 ✅ Completed by {interaction.user.display_name}"
            )
        except Exception:
            pass

        e = discord.Embed(
            title=f"{EMOJI_VOUCH}  Index Complete",
            description=(
                f"The **{t['index_type']}** index has been marked as complete by {interaction.user.mention}.\n"
                f"Thank you for using TradeGG Index Service!"
            ),
            color=0x9B59B6,
            timestamp=interaction.created_at
        )
        e.add_field(name="👮  Completed By", value=f"{interaction.user.mention}\n`{interaction.user.display_name}`",       inline=True)
        e.add_field(name="👤  Client",        value=owner_m.mention if owner_m else "?",                                    inline=True)
        e.add_field(name="💎  Index",         value=f"{info['emoji']} **{t['index_type']}**",                               inline=True)
        e.add_field(
            name="\u200b",
            value=f"✅ **Completed**  ·  <t:{complete_ts}:R>  ·  <t:{complete_ts}:F>",
            inline=False
        )
        e.set_thumbnail(url=interaction.user.display_avatar.url)
        e.set_footer(text=f"✦ TradeGG  ·  Index Service  ·  ID: {interaction.channel.id}", icon_url=CONFIG["SERVER_ICON"])
        await interaction.response.send_message(embed=e)

        # Log to INDEX_CONFIRM_LOG_CHANNEL_ID
        lc = interaction.client.get_channel(CONFIG["INDEX_CONFIRM_LOG_CHANNEL_ID"])
        if lc:
            le = discord.Embed(
                title="🏁  Index Complete ✦ TradeGG",
                description=f"{interaction.channel.mention} marked complete by {interaction.user.mention}",
                color=0x9B59B6,
                timestamp=interaction.created_at
            )
            le.set_author(
                name=f"Completed by {interaction.user.display_name}  ·  {interaction.user.id}",
                icon_url=interaction.user.display_avatar.url
            )
            le.add_field(name="💎  Index Type",  value=f"{info['emoji']} {t['index_type']}",             inline=True)
            le.add_field(name="👤  Client",       value=owner_m.mention if owner_m else "Unknown",        inline=True)
            le.add_field(name="👮  Completed By", value=interaction.user.mention,                          inline=True)
            le.add_field(name="🔨  Claimed By",   value=claimer_m.mention if claimer_m else "Unknown",    inline=True)
            le.add_field(name="💳  Payment",      value=f"`{t.get('payment', 'N/A')}`",                   inline=True)
            le.add_field(name="🔐  Collateral",   value=f"`{t.get('collat', 'N/A')}`",                    inline=True)
            le.add_field(name="🕐  Completed",    value=f"<t:{complete_ts}:F>",                           inline=True)
            le.set_thumbnail(url=owner_m.display_avatar.url if owner_m else interaction.user.display_avatar.url)
            le.set_footer(text=f"✦ TradeGG  ·  Index ID: {interaction.channel.id}", icon_url=CONFIG["SERVER_ICON"])
            await lc.send(embed=le)
        save_tickets_db()

    @discord.ui.button(label="Close", style=discord.ButtonStyle.red, custom_id="index_close", emoji="🔒")
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.channel.id not in active_index_tickets:
            await interaction.response.send_message("❌ Ticket not found in database!", ephemeral=True); return
        t = active_index_tickets[interaction.channel.id]
        supreme_role = interaction.guild.get_role(CONFIG["SUPREME_ROLE_ID"])
        has_supreme  = supreme_role in interaction.user.roles if supreme_role else False
        is_owner     = interaction.user.id == t["owner"]
        if not has_supreme and not is_owner and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Only **OG Middleman** or the ticket creator can close this ticket!", ephemeral=True); return
        channel_id = interaction.channel.id

        async def do_close_index(inner_interaction: discord.Interaction):
            if channel_id not in active_index_tickets: return
            t2 = active_index_tickets[channel_id]
            messages = []
            async for msg in inner_interaction.channel.history(limit=None, oldest_first=True): messages.append(msg)
            owner_m   = inner_interaction.guild.get_member(t2["owner"])
            claimer_m = inner_interaction.guild.get_member(t2["claimed_by"]) if t2["claimed_by"] else None
            lines = [f"Index Transcript — #{inner_interaction.channel.name}",
                     f"Opener    : {owner_m.name if owner_m else t2['owner']}",
                     f"Claimed By: {claimer_m.name if claimer_m else 'Unclaimed'}",
                     f"Closed By : {inner_interaction.user.name}",
                     f"Index Type: {t2['index_type']}",
                     f"Closed At : {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC", "", "─"*60, ""]
            for msg in messages: lines.append(f"[{msg.created_at.strftime('%H:%M:%S')}] {msg.author.name}: {msg.content or '[embed/attachment]'}")
            lines += ["", "─"*60, "⚡ Powered by TradeGG — Trading & MM Server"]
            file_obj = discord.File(fp=io.BytesIO("\n".join(lines).encode("utf-8")), filename=f"index-{channel_id}.txt")
            lc = inner_interaction.client.get_channel(CONFIG["INDEX_LOG_CHANNEL_ID"])
            if lc:
                close_ts = int(datetime.utcnow().timestamp())
                info2 = INDEX_TYPES.get(t2["index_type"], {"emoji": "💎", "color": 0x2B6CB0})
                le = discord.Embed(
                    title="🔒  Index Ticket Closed ✦ TradeGG",
                    description=(
                        f"Ticket closed by {inner_interaction.user.mention}\n"
                        f"**#{inner_interaction.channel.name}**"
                    ),
                    color=0xE74C3C,
                    timestamp=datetime.utcnow()
                )
                le.set_author(
                    name=f"Closed by {inner_interaction.user.display_name}  ·  {inner_interaction.user.id}",
                    icon_url=inner_interaction.user.display_avatar.url
                )
                le.add_field(name="💎  Index Type",  value=f"{info2['emoji']} {t2['index_type']}",           inline=True)
                le.add_field(name="👤  Client",       value=owner_m.mention if owner_m else "Unknown",        inline=True)
                le.add_field(name="👮  Claimed By",   value=claimer_m.mention if claimer_m else "Unclaimed",  inline=True)
                le.add_field(name="🔒  Closed By",    value=inner_interaction.user.mention,                    inline=True)
                le.add_field(name="💬  Messages",     value=f"`{len(messages)}`",                              inline=True)
                le.add_field(name="🕐  Closed",       value=f"<t:{close_ts}:F>",                              inline=True)
                le.set_thumbnail(url=inner_interaction.user.display_avatar.url)
                le.set_footer(text=f"✦ TradeGG  ·  Index ID: {channel_id}", icon_url=CONFIG["SERVER_ICON"])
                await lc.send(embed=le, file=file_obj)
            if channel_id in active_index_tickets: del active_index_tickets[channel_id]
            save_tickets_db()
            await inner_interaction.channel.delete()

        class IndexConfirmCloseView(discord.ui.View):
            def __init__(self):
                super().__init__(timeout=30)

            @discord.ui.button(label="Yes, Close", style=discord.ButtonStyle.red, emoji="✅")
            async def confirm(self, inner: discord.Interaction, btn: discord.ui.Button):
                for item in self.children: item.disabled = True
                await inner.response.edit_message(view=self)
                await inner.channel.send("🔒  Closing index ticket in **5 seconds**...")
                await do_close_index(inner)

            @discord.ui.button(label="Cancel", style=discord.ButtonStyle.grey, emoji="❌")
            async def cancel(self, inner: discord.Interaction, btn: discord.ui.Button):
                for item in self.children: item.disabled = True
                cancelled_embed = discord.Embed(title="↩️  Cancelled ✦ No Action Taken", description="The ticket close has been cancelled.", color=0x23272A)
                cancelled_embed.set_footer(text="✦ TradeGG  ·  No action taken", icon_url=CONFIG["SERVER_ICON"])
                await inner.response.edit_message(embed=cancelled_embed, view=self)

            async def on_timeout(self):
                pass

        confirm_embed = discord.Embed(title="🔒  Close Ticket? ✦ Confirm", description="Are you sure you want to close this ticket?\nThis action **cannot be undone**.", color=0xED4245)
        confirm_embed.set_footer(text="✦ TradeGG  ·  Expires in 30 seconds", icon_url=CONFIG["SERVER_ICON"])
        view = IndexConfirmCloseView()
        await interaction.response.send_message(embed=confirm_embed, view=view, ephemeral=True)


# ─── BOT EVENTS ────────────────────────────────────────────────────────────────

@bot.event
async def on_ready():
    print(f'🚀 {bot.user} is now online!')
    # ── Update bot profile picture & banner to TradeGG ────────
    try:
        import aiohttp
        pfp_url    = "https://media.discordapp.net/attachments/1450167763770544238/1484839170525499574/IMG_2491.webp?ex=69bfafbd&is=69be5e3d&hm=88d4634f33fcb397f37c90e6fa29a7c297772cabcc430466418825b2ed8b81bd&=&format=webp&width=230&height=230"
        banner_url = "https://media.discordapp.net/attachments/1450167763770544238/1484839170965766284/931a5f8233c77c1bb9f285d4e01239fc.webp?ex=69bfafbd&is=69be5e3d&hm=f746df710bfa39bb94930a5e8e7672dde33aeaf94a519f752ba3b9ea5b73b58d&=&format=webp&width=1843&height=1035"
        async with aiohttp.ClientSession() as session:
            async with session.get(pfp_url) as resp:
                if resp.status == 200:
                    avatar_bytes = await resp.read()
                else:
                    avatar_bytes = None
                    print(f"[PFP] Failed to fetch avatar: HTTP {resp.status}")
            async with session.get(banner_url) as resp:
                if resp.status == 200:
                    banner_bytes = await resp.read()
                else:
                    banner_bytes = None
                    print(f"[Banner] Failed to fetch banner: HTTP {resp.status}")
        edit_kwargs = {}
        if avatar_bytes: edit_kwargs["avatar"] = avatar_bytes
        if banner_bytes: edit_kwargs["banner"] = banner_bytes
        if edit_kwargs:
            await bot.user.edit(**edit_kwargs)
            print(f"[Profile] Updated: {', '.join(edit_kwargs.keys())}")
    except Exception as e:
        print(f"[Profile] Could not update bot profile: {e}")
    bot.add_view(TradeTypeView())
    bot.add_view(SupportPanelView())
    bot.add_view(IndexPanelView())
    bot.add_view(TicketActionViewPersistent())
    bot.add_view(SupportActionViewPersistent())
    bot.add_view(IndexActionViewPersistent())
    # AntiNuke: snapshot all guilds on startup
    for guild in bot.guilds:
        await _an_snapshot_guild(guild)
    print(f"[AntiNuke] Snapshots taken for {len(bot.guilds)} guild(s).")


@bot.event
async def on_message(message):
    if message.author.bot:
        return
    if message.author.id in afk_users:
        afk_info = afk_users.pop(message.author.id)
        mins = int((datetime.utcnow() - afk_info["time"]).total_seconds() // 60)
        e = discord.Embed(description=f"{EMOJI_VOUCH}  Welcome back {message.author.mention}! You were AFK for **{mins}** minute(s).", color=0x57F287)
        e.set_footer(text="✦ TradeGG  ·  AFK removed", icon_url=CONFIG["SERVER_ICON"])
        await message.channel.send(embed=e, delete_after=8)
    for mentioned in message.mentions:
        if mentioned.id in afk_users and mentioned.id != message.author.id:
            e = discord.Embed(description=f"💤  {mentioned.mention} is AFK: **{afk_users[mentioned.id]['reason']}**", color=0x23272A)
            e.set_footer(text="✦ TradeGG  ·  User is AFK", icon_url=CONFIG["SERVER_ICON"])
            await message.channel.send(embed=e, delete_after=8)
    if message.content.startswith("+afk"):
        message.content = ".afk " + message.content[4:].strip()
        ctx = await bot.get_context(message)
        if ctx.command: await bot.invoke(ctx)
        return
    if message.content.startswith("+w"):
        message.content = ".w " + message.content[2:].strip()
        ctx = await bot.get_context(message)
        if ctx.command: await bot.invoke(ctx)
        return
    # Set guild context for CONFIG lookups
    if message.guild:
        CONFIG.set_guild(message.guild.id)
    # AntiNuke: @everyone/@here spam detection
    if message.guild and message.mention_everyone:
        if _an_record(message.author.id, "mention_everyone"):
            asyncio.create_task(_an_punish(message.guild, message.author.id,
                f"@everyone/@here spam ({message.channel})", "mention_everyone"))
            try:
                await message.delete()
            except Exception:
                pass
    await bot.process_commands(message)


# ─── SLASH COMMANDS ────────────────────────────────────────────────────────────

@bot.command(name="panel")
@commands.has_permissions(administrator=True)
async def panel(ctx):
    try: await ctx.message.delete()
    except: pass
    embed = discord.Embed(
        title="🛡️  TradeGG ✦ Trading & MM",
        description=(
            f"**✦ Welcome to TradeGG ✦**\n**Your trusted Trading & Middleman server.**\n\n"
            f"Open a ticket to get a verified middleman for your trade.\n\n"
            f"✅  Verified & trusted staff\n"
            f"⚡  Lightning-fast claim times\n"
            f"🔒  100% secure & scam-free\n\n"
            f"**Select your trade type below to get started 👇**"
        ),
        color=0x5865F2
    )
    embed.set_image(url=CONFIG["SERVER_BANNER"])
    embed.set_thumbnail(url=CONFIG["SERVER_ICON"])
    embed.set_footer(text="✦ TradeGG  ·  Your safety is our priority", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=embed, view=TradeTypeView())

@panel.error
async def panel_error(ctx, error):
    if isinstance(error, commands.MissingPermissions): await ctx.send("❌ You need **Administrator** permissions!", delete_after=5)


@bot.command(name="supportpanel")
@commands.has_permissions(administrator=True)
async def supportpanel(ctx):
    try: await ctx.message.delete()
    except: pass
    embed = discord.Embed(title="🎟️  TradeGG ✦ Support Center",
        description=("**Need help? We're here for you.**\n\nOur support team handles all issues quickly and professionally.\n\n"
                     f"**📂 What we can help with:**\n❓ **General Questions** — Server info, how things work\n{EMOJI_SCAM} **Report a Scammer** — Someone tried to scam you\n"
                     "⚖️ **Appeals / Unbans** — Contest a punishment\n📋 **Staff Reports** — Report misconduct\n💸 **Trade Issues** — Problems with a middleman trade\n📩 **Other** — Anything else\n\n"
                     "**📌 Before opening a ticket:**\n• Check the rules and FAQ channels first\n• Do **not** ping staff directly\n• Be ready to provide evidence if needed\n\n**👇 Select a category below to open a ticket**"),
        color=0x5865F2)
    embed.set_image(url=CONFIG["SERVER_BANNER"])
    embed.set_thumbnail(url=CONFIG["SERVER_ICON"])
    embed.set_footer(text="✦ TradeGG  ·  Support Center  ·  We respond as fast as possible", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=embed, view=SupportPanelView())

@supportpanel.error
async def supportpanel_error(ctx, error):
    if isinstance(error, commands.MissingPermissions): await ctx.send("❌ You need **Administrator** permissions!", delete_after=5)


@bot.command(name="indexpanel")
@commands.has_permissions(administrator=True)
async def indexpanel(ctx):
    try: await ctx.message.delete()
    except: pass
    embed = discord.Embed(
        title="💎  TradeGG ✦ Index Service",
        description=(
            "Welcome to **TradeGG Index Service** — fast, trusted, and professional.\n"
            "Select your base type from the dropdown below to open a ticket and get started.\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
        ),
        color=0x5865F2
    )
    embed.add_field(
        name="🌈  Available Index Types",
        value=(
            "🌈 **Rainbow**  ·  Rainbow base\n"
            "🍬 **Candy**  ·  Candy base\n"
            "☢️ **Radioactive**  ·  Radioactive base\n"
            "☯️ **Yinyang**  ·  Yinyang base\n"
            "🌌 **Galaxy**  ·  Galaxy base\n"
            "🏆 **Gold**  ·  Gold base\n"
            "💎 **Diamond**  ·  Diamond base"
        ),
        inline=True
    )
    embed.add_field(
        name="📋  How It Works",
        value=(
            "① Select your index type below\n"
            "② Fill in the request form\n"
            "③ A staff member claims your ticket\n"
            "④ Complete the index together\n"
            "⑤ Get confirmed & close the ticket"
        ),
        inline=True
    )
    embed.add_field(
        name="\u200b",
        value="*Select an option from the dropdown below to open your ticket.*",
        inline=False
    )
    embed.set_image(url=CONFIG["SERVER_BANNER"])
    embed.set_thumbnail(url=CONFIG["SERVER_ICON"])
    embed.set_footer(text="✦ TradeGG  ·  Index Service  ·  Fast & Reliable", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=embed, view=IndexPanelView())

@indexpanel.error
async def indexpanel_error(ctx, error):
    if isinstance(error, commands.MissingPermissions): await ctx.send("❌ You need **Administrator** permissions!", delete_after=5)


@bot.command(name="rules")
@commands.has_permissions(administrator=True)
async def rules(ctx):
    try: await ctx.message.delete()
    except: pass
    embed = discord.Embed(title="📋  TradeGG ✦ Server Rules", description="**Welcome to TradeGG! 🎮**\n\n> 📜 Read and follow all rules carefully\n> 🛡️ These keep our community safe and trusted\n> ⚡ Violations may result in a ban", color=0x5865F2, timestamp=datetime.utcnow())
    embed.set_image(url=CONFIG["SERVER_BANNER"])
    for rule in SERVER_RULES: embed.add_field(name=f"`{rule['number']}` {rule['title']}", value=rule['description'], inline=False)
    embed.add_field(name=f"{EMOJI_WARN}  Important", value="Breaking rules may result in warnings, mutes, or bans.", inline=False)
    embed.set_thumbnail(url=CONFIG["SERVER_ICON"])
    embed.set_footer(text="✦ TradeGG  ·  Stay Safe, Trade Smart", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=embed)


@bot.command(name="add")
async def add_user(ctx, user: discord.Member = None):
    try: await ctx.message.delete()
    except: pass
    if user is None: await ctx.send("❌ Usage: `$add @user`", delete_after=8); return
    if ctx.channel.id not in active_tickets and ctx.channel.id not in active_support_tickets:
        await ctx.send("❌ This is not a ticket channel!", delete_after=8); return
    # Must be admin, the ticket owner, or the claimer to add someone
    ticket = active_tickets.get(ctx.channel.id) or active_support_tickets.get(ctx.channel.id) or {}
    is_owner   = ticket.get("owner") == ctx.author.id
    is_claimer = ticket.get("claimed_by") == ctx.author.id
    if not ctx.author.guild_permissions.administrator and not is_owner and not is_claimer:
        await ctx.send("❌ Only the ticket owner, claimer, or an admin can add users.", delete_after=8); return
    await ctx.channel.set_permissions(user, view_channel=True, send_messages=True, read_message_history=True)
    # Track added users
    if ctx.channel.id in active_tickets:
        active_tickets[ctx.channel.id].setdefault("added_users", [])
        if user.id not in active_tickets[ctx.channel.id]["added_users"]:
            active_tickets[ctx.channel.id]["added_users"].append(user.id)
        save_tickets_db()
    e = discord.Embed(description=f"{EMOJI_VOUCH}  Added {user.mention} to the ticket!", color=0x57F287)
    e.set_footer(text="✦ TradeGG  ·  User added", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)


@bot.command(name="close")
async def close_ticket(ctx):
    try: await ctx.message.delete()
    except: pass
    if ctx.channel.id not in active_tickets:
        await ctx.send("❌ This is not a MM ticket channel! Use the **Close** button inside support tickets.", delete_after=8); return
    ticket = active_tickets[ctx.channel.id]
    if not ctx.author.guild_permissions.administrator and ticket["claimed_by"] != ctx.author.id and ticket["claimed_by"] is not None:
        await ctx.send("❌ Only the middleman who claimed this ticket can close it!", delete_after=8); return
    confirm_embed = discord.Embed(title="🔒  Close Ticket? ✦ Confirm", description="Are you sure you want to close this ticket?\nThe transcript will be saved automatically.", color=0xED4245)
    confirm_embed.set_footer(text="✦ TradeGG  ·  Expires in 30 seconds", icon_url=CONFIG["SERVER_ICON"])
    view = make_mm_confirm_view(ctx.channel, ctx.author.id)
    await ctx.send(embed=confirm_embed, view=view)


@bot.command(name="claim")
async def claim_ticket(ctx):
    try: await ctx.message.delete()
    except: pass
    if ctx.channel.id not in active_tickets:
        await ctx.send("❌ This is not a ticket channel!", delete_after=8); return
    ticket = active_tickets[ctx.channel.id]
    if ticket["claimed_by"]:
        await ctx.send("❌ This ticket is already claimed!", delete_after=8); return
    if ctx.author.id == ticket["owner"]:
        await ctx.send("❌ You cannot claim your own ticket!", delete_after=8); return
    # Check ROLE_PERMISSIONS_V2 claim perm, fallback to legacy
    claim_perm_key = {"Small Trade": "claim_small", "Big Trade": "claim_big", "Massive Trade": "claim_massive"}.get(ticket["type"])
    if not ctx.author.guild_permissions.administrator:
        if claim_perm_key and not _member_has_perm(ctx.author, claim_perm_key):
            legacy_key = {"Small Trade":"SMALL_TRADE_CLAIM_ROLE_ID","Big Trade":"BIG_TRADE_CLAIM_ROLE_ID","Massive Trade":"MASSIVE_TRADE_CLAIM_ROLE_ID"}.get(ticket["type"])
            legacy_role = ctx.guild.get_role(CONFIG.get(legacy_key)) if legacy_key else None
            if not legacy_role or legacy_role not in ctx.author.roles:
                await ctx.send(f"❌ You don't have permission to claim **{ticket['type']}** tickets!", delete_after=8); return

    ticket["claimed_by"] = ctx.author.id

    # Lock channel: hide from all claim-role staff, keep owner + added users
    guild = ctx.guild
    owner = guild.get_member(ticket["owner"])
    added_users = ticket.get("added_users", [])
    perms_v2 = guild_configs.get(guild.id, {}).get("ROLE_PERMISSIONS_V2", {})
    role_ids_map = guild_configs.get(guild.id, {}).get("ROLE_IDS", {})
    all_claim_keys = {"claim_small", "claim_big", "claim_massive"}
    for rname, rperms in perms_v2.items():
        if any(k in rperms for k in all_claim_keys):
            rid  = role_ids_map.get(rname)
            role = guild.get_role(rid) if rid else None
            if role:
                try: await ctx.channel.set_permissions(role, view_channel=False, send_messages=False)
                except Exception: pass
    for key in ("MIDDLEMAN_ROLE_ID","LEAD_COORD_ROLE_ID","TRUSTED_TRADER_ROLE_ID"):
        role = guild.get_role(CONFIG.get(key))
        if role:
            try: await ctx.channel.set_permissions(role, view_channel=False, send_messages=False)
            except Exception: pass
    await ctx.channel.set_permissions(ctx.author, view_channel=True, send_messages=True, read_message_history=True)
    if owner: await ctx.channel.set_permissions(owner, view_channel=True, send_messages=True, read_message_history=True)
    for uid in added_users:
        m = guild.get_member(uid)
        if m: await ctx.channel.set_permissions(m, view_channel=True, send_messages=True, read_message_history=True)

    e = discord.Embed(title=f"{EMOJI_VOUCH}  Ticket Claimed", description=f"Claimed by {ctx.author.mention}", color=0x57F287, timestamp=datetime.utcnow())
    e.set_author(name=ctx.author.display_name, icon_url=ctx.author.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  Ticket locked to this middleman", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)
    lc = bot.get_channel(CONFIG["LOG_CHANNEL_ID"])
    if lc:
        owner = ctx.guild.get_member(ticket["owner"])
        le = discord.Embed(title="✋  Ticket Claimed ✦ TradeGG", color=0x57F287, timestamp=datetime.utcnow())
        le.set_author(name=f"Claimed by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
        le.add_field(name="📍  Channel",      value=ctx.channel.mention,                      inline=True)
        le.add_field(name="✋  Claimed By",   value=ctx.author.mention,                       inline=True)
        le.add_field(name="👤  Ticket Owner", value=owner.mention if owner else "`Unknown`",  inline=True)
        le.add_field(name="💰  Value",  value=f"`{str(ticket.get('value_raw','N/A'))}`", inline=True)
        le.set_footer(text=f"✦ TradeGG  ·  Ticket ID: {ctx.channel.id}", icon_url=CONFIG["SERVER_ICON"])
        await lc.send(embed=le)
    save_tickets_db()


@bot.command(name="unclaim")
async def unclaim_ticket(ctx):
    try: await ctx.message.delete()
    except: pass
    if ctx.channel.id not in active_tickets:
        await ctx.send("❌ This is not a ticket channel!", delete_after=8); return
    ticket = active_tickets[ctx.channel.id]
    if ticket["claimed_by"] != ctx.author.id and not ctx.author.guild_permissions.administrator:
        await ctx.send("❌ You haven't claimed this ticket!", delete_after=8); return
    old_claimer_id = ticket["claimed_by"]
    ticket["claimed_by"] = None
    # Remove old claimer's overwrite
    if old_claimer_id:
        old_claimer = ctx.guild.get_member(old_claimer_id)
        if old_claimer: await ctx.channel.set_permissions(old_claimer, overwrite=None)
    # Restore view access to all roles that can claim this ticket type
    claim_roles = _get_claim_roles_for_type(ctx.guild, ticket["type"])
    for role in claim_roles:
        await ctx.channel.set_permissions(role, view_channel=True, send_messages=True, read_message_history=True)
    e = discord.Embed(title="🔓  Ticket Unclaimed ✦ Now Open", description=f"{ctx.author.mention} has unclaimed this ticket. Any eligible staff can now claim it.", color=0x23272A, timestamp=datetime.utcnow())
    e.set_footer(text="✦ TradeGG  ·  Open for claiming again", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)
    save_tickets_db()


@bot.command(name="transcript")
async def transcript_command(ctx):
    try: await ctx.message.delete()
    except: pass
    if ctx.channel.id not in active_tickets:
        await ctx.send("❌ This is not a ticket channel!", delete_after=8); return
    await save_transcript_and_send(ctx.channel, ctx.author)
    await ctx.send(f"{EMOJI_VOUCH}  Transcript saved!", delete_after=8)


@bot.command(name="rename")
async def rename_ticket(ctx, *, new_name: str = None):
    try: await ctx.message.delete()
    except: pass
    if new_name is None: await ctx.send("❌ Usage: `$rename <new name>`", delete_after=8); return
    if ctx.channel.id not in active_tickets and ctx.channel.id not in active_support_tickets:
        await ctx.send("❌ This is not a ticket channel!", delete_after=8); return
    old_name = ctx.channel.name
    prefix = "🎫︱" if ctx.channel.id in active_tickets else "🎟︱"
    await ctx.channel.edit(name=f"{prefix}{new_name}")
    e = discord.Embed(description=f"{EMOJI_VOUCH}  Renamed `{old_name}` → `{prefix}{new_name}`", color=0x57F287)
    e.set_footer(text="✦ TradeGG  ·  Channel renamed", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)


@bot.command(name="transfer")
async def transfer(ctx, middleman: discord.Member = None):
    try: await ctx.message.delete()
    except: pass
    if middleman is None: await ctx.send("❌ Usage: `$transfer @middleman`", delete_after=8); return
    if ctx.channel.id not in active_tickets:
        await ctx.send("❌ This is not a ticket channel!", delete_after=8); return
    ticket = active_tickets[ctx.channel.id]
    old_claimer = ctx.guild.get_member(ticket["claimed_by"]) if ticket["claimed_by"] else None
    ticket["claimed_by"] = middleman.id
    await ctx.channel.set_permissions(middleman, view_channel=True, send_messages=True)
    e = discord.Embed(title="🔄  Ticket Transferred ✦ TradeGG", description=f"Transferred to {middleman.mention}.", color=0x5865F2, timestamp=datetime.utcnow())
    e.set_author(name=f"Transferred by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
    e.add_field(name="🔀  Transferred By", value=ctx.author.mention,                                   inline=True)
    e.add_field(name="📤  Previous MM",    value=old_claimer.mention if old_claimer else "`Unclaimed`", inline=True)
    e.add_field(name="📥  New MM",         value=middleman.mention,                                    inline=True)
    e.set_thumbnail(url=middleman.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  Ticket transferred", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)
    save_tickets_db()


@bot.command(name="manageban")
async def manageban(ctx, target: discord.User = None, action: str = None, *, reason: str = "No reason provided"):
    try: await ctx.message.delete()
    except: pass
    if not _member_has_perm(ctx.author, "ban"):
        await ctx.send("❌ You do not have permission to ban users.", delete_after=8); return
    if target is None or action not in ("ban", "unban"):
        await ctx.send("❌ Usage: `$manageban @user ban/unban [reason]`", delete_after=8); return
    if action == "ban":
        try: await ctx.guild.ban(target, reason=reason, delete_message_days=0); color, emoji, action_text = discord.Color.red(), "🔨", "Banned"
        except (discord.Forbidden, discord.HTTPException) as ex: await ctx.send(f"❌ Failed: {ex}", delete_after=8); return
    else:
        try: await ctx.guild.unban(target, reason=reason); color, emoji, action_text = discord.Color.green(), "✅", "Unbanned"
        except (discord.NotFound, discord.Forbidden, discord.HTTPException) as ex: await ctx.send(f"❌ Failed: {ex}", delete_after=8); return
    e = discord.Embed(title=f"{emoji}  User {action_text}", description=f"{target.mention} has been **{action_text.lower()}**.", color=color, timestamp=datetime.utcnow())
    e.set_author(name=f"Action by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
    e.add_field(name="👤  User",       value=f"{target.mention}\n`{target.id}`", inline=True)
    e.add_field(name="🛡️  Moderator",  value=ctx.author.mention,                 inline=True)
    e.add_field(name="📝  Reason",     value=reason,                             inline=False)
    e.set_thumbnail(url=target.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  Moderation", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)
    lc = bot.get_channel(CONFIG["LOG_CHANNEL_ID"])
    if lc: await lc.send(embed=e)


@bot.command(name="middleman1")
async def middleman1(ctx):
    try: await ctx.message.delete()
    except: pass
    e = discord.Embed(title="🔁  How Middleman Trades Work", description="• A middleman is a trusted go-between who holds payment until the seller delivers goods or services.\n• The funds are released once the buyer confirms everything is as agreed.\n• This process helps prevent scams, build trust, and resolve disputes.\n• Common in valuable games, real-life money trades, in-game currency, and collectibles.\n• Only works safely if the middleman is reputable and verified.", color=0x5865F2)
    e.set_image(url="https://media.discordapp.net/attachments/1419476852765884619/1448418105041752086/middleman1_2.webp?ex=6994d5fa&is=6993847a&hm=b9ae314b546ed7e4b0f817f694f976155d39a6556af80a6ccaaff8949dc221d4&=&format=webp&width=587&height=451")
    e.set_footer(text="✦ TradeGG  ·  Middleman Guide", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)


@bot.command(name="middleman2")
async def middleman2(ctx):
    try: await ctx.message.delete()
    except: pass
    e = discord.Embed(title="🤲  How Mutual Trades Work via MM", description="• A middleman is a trusted go-between who receives items from both parties.\n• Once verified, the middleman distributes the items to each party as agreed.\n• This process ensures fairness and prevents scams.\n• Common in mutual trades, swaps, and high-value exchanges.\n• Only works safely if the middleman is reputable and verified.", color=0x5865F2)
    e.set_image(url="https://media.discordapp.net/attachments/1419476852765884619/1448418858716102696/middleman2_1.webp?ex=6994d6ae&is=6993852e&hm=e02d51aaa3f9c2083856d4c279be2715bbc3defc22ce53562ff1d868a54ce7a3&=&format=webp&width=611&height=342")
    e.set_footer(text="✦ TradeGG  ·  Middleman Guide", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)


# ─── PREFIX COMMANDS ───────────────────────────────────────────────────────────

@bot.command(name="afk")
async def afk(ctx, *, reason: str = "AFK"):
    afk_users[ctx.author.id] = {"reason": reason, "time": datetime.utcnow()}
    e = discord.Embed(description=f"💤  {ctx.author.mention} is now AFK: **{reason}**", color=0x23272A)
    e.set_thumbnail(url=ctx.author.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  AFK", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)


@bot.command(name="w", aliases=["whois"])
async def whois(ctx, member: discord.Member = None):
    if member is None: member = ctx.author
    key_perms = []
    perms = member.guild_permissions
    if perms.administrator:   key_perms.append("Administrator")
    if perms.ban_members:     key_perms.append("Ban Members")
    if perms.kick_members:    key_perms.append("Kick Members")
    if perms.manage_guild:    key_perms.append("Manage Server")
    if perms.manage_roles:    key_perms.append("Manage Roles")
    if perms.manage_channels: key_perms.append("Manage Channels")
    if perms.manage_messages: key_perms.append("Manage Messages")
    if perms.mention_everyone:key_perms.append("Mention Everyone")
    if perms.moderate_members:key_perms.append("Timeout Members")
    roles     = [r for r in reversed(member.roles) if r.name != "@everyone"]
    roles_str = " ".join(r.mention for r in roles) if roles else "None"
    vouches   = vouch_data.get(member.id, {}).get("count", 0)
    color     = member.top_role.color if member.top_role.name != "@everyone" else discord.Color(0x2B6CB0)
    e = discord.Embed(color=color, timestamp=datetime.utcnow())
    e.set_author(name=f"{EMOJI_SEARCH} {str(member)}", icon_url=member.display_avatar.url)
    e.set_thumbnail(url=member.display_avatar.url)
    e.add_field(name="🕐  Joined",      value=f"<t:{int(member.joined_at.timestamp())}:F>" if member.joined_at else "`Unknown`", inline=True)
    e.add_field(name="📅  Registered",  value=f"<t:{int(member.created_at.timestamp())}:F>", inline=True)
    e.add_field(name="⭐  Vouches",     value=f"{EMOJI_VOUCH}  `{vouches}`", inline=True)
    if member.id in afk_users: e.add_field(name="💤  AFK", value=afk_users[member.id]["reason"], inline=True)
    e.add_field(name=f"🎭  Roles [{len(roles)}]", value=roles_str[:1024], inline=False)
    e.add_field(name="🔑  Key Permissions", value=", ".join(key_perms) if key_perms else "`None`", inline=False)
    e.set_footer(text="✦ TradeGG  ·  ID: " + str(member.id), icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)


vouch_data     = load_vouch_data()
vouch_channel_id = 1470188197588893863

@bot.command(name="setvouch")
@commands.has_permissions(administrator=True)
async def setvouch(ctx, member: discord.Member = None, amount: int = None):
    """Set vouch count for a user. Usage: .setvouch @user 630"""
    try: await ctx.message.delete()
    except: pass
    if member is None or amount is None:
        await ctx.send("❌ Usage: `$setvouch @user <amount>`  e.g. `$setvouch @Rick 630`", delete_after=8); return
    if amount < 0:
        await ctx.send("❌ Amount cannot be negative.", delete_after=8); return
    if member.id not in vouch_data:
        vouch_data[member.id] = {"count": 0, "vouches": []}
    old_count = vouch_data[member.id]["count"]
    vouch_data[member.id]["count"] = amount
    save_vouch_data()
    e = discord.Embed(title=f"{EMOJI_VOUCH}  Vouch Count Set", color=0x57F287, timestamp=datetime.utcnow())
    e.set_author(name=f"Set by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
    e.add_field(name="👤  User",       value=member.mention,   inline=True)
    e.add_field(name="📊  Old Count",  value=f"`{old_count}`", inline=True)
    e.add_field(name="✅  New Count",  value=f"`{amount}`",    inline=True)
    e.set_thumbnail(url=member.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  Vouch System", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)
    lc = bot.get_channel(CONFIG["LOG_CHANNEL_ID"])
    if lc: await lc.send(embed=e)

@setvouch.error
async def setvouch_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ You need **Administrator** permissions!", delete_after=5)
    elif isinstance(error, commands.MemberNotFound):
        await ctx.send("❌ User not found. Try mentioning them or using their ID.", delete_after=8)
    elif isinstance(error, commands.BadArgument):
        await ctx.send("❌ Amount must be a whole number. Usage: `$setvouch @user 630`", delete_after=8)
    else:
        await ctx.send(f"❌ Usage: `$setvouch @user <amount>`", delete_after=8)


@bot.command(name="setvouchchannel")
@commands.has_permissions(administrator=True)
async def setvouchchannel(ctx, channel: discord.TextChannel):
    global vouch_channel_id
    vouch_channel_id = channel.id
    e = discord.Embed(description=f"{EMOJI_VOUCH}  Vouch channel set to {channel.mention}.", color=0x57F287)
    e.set_footer(text="✦ TradeGG  ·  Vouch System", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)


@bot.command(name="checkvouch")
async def checkvouch(ctx, member: discord.Member = None):
    try: await ctx.message.delete()
    except: pass
    if member is None: await ctx.send("❌ Usage: `$checkvouch @user`", delete_after=8); return
    data   = vouch_data.get(member.id, {"count": 0, "vouches": []})
    recent = data.get("vouches", [])[-5:]
    e = discord.Embed(title=f"{EMOJI_VOUCH}  Vouches for {member.display_name}", color=0x5865F2, timestamp=datetime.utcnow())
    e.set_author(name=member.display_name, icon_url=member.display_avatar.url)
    e.set_thumbnail(url=member.display_avatar.url)
    e.add_field(name="📊  Total Vouches", value=f"`{data['count']}`", inline=False)
    if recent:
        reviews = ""
        for v in reversed(recent):
            voucher = ctx.guild.get_member(v["from"])
            from_id = v["from"]
            reviews += f"• {voucher.mention if voucher else f'`{from_id}`'}: {v['review']}\n"
        e.add_field(name="Recent Reviews", value=reviews[:1024], inline=False)
    else:
        e.add_field(name="Recent Reviews", value="No reviews yet.", inline=False)
    e.set_footer(text="✦ TradeGG  ·  Vouch System", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)


@bot.command(name="vouch")
async def vouch(ctx, member: discord.Member = None, *, review: str = None):
    try: await ctx.message.delete()
    except: pass
    if member is None or review is None:
        await ctx.send("❌ Usage: `$vouch @user <review>`", delete_after=8); return
    if member.id == ctx.author.id: await ctx.send("❌ You cannot vouch for yourself!", delete_after=8); return
    if member.bot: await ctx.send("❌ You cannot vouch for a bot!", delete_after=8); return
    if member.id not in vouch_data: vouch_data[member.id] = {"count": 0, "vouches": []}
    vouch_data[member.id]["count"] += 1
    vouch_data[member.id]["vouches"].append({"from": ctx.author.id, "review": review, "at": datetime.utcnow().isoformat()})
    total = vouch_data[member.id]["count"]
    ve = discord.Embed(title=f"{EMOJI_VOUCH}  New Vouch", color=0x5865F2, timestamp=datetime.utcnow())
    ve.set_author(name=f"Vouched by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
    ve.add_field(name="👤  Middleman",     value=member.mention,     inline=True)
    ve.add_field(name="🤝  Vouched By",    value=ctx.author.mention, inline=True)
    ve.add_field(name="📊  Total Vouches", value=f"`{total}`",       inline=True)
    ve.add_field(name="💬  Review",        value=review,             inline=False)
    ve.set_thumbnail(url=member.display_avatar.url)
    ve.set_footer(text="✦ TradeGG  ·  Vouch System", icon_url=CONFIG["SERVER_ICON"])
    tc = bot.get_channel(vouch_channel_id) if vouch_channel_id else ctx.channel
    await tc.send(embed=ve)
    msg = f"✅ Vouch recorded! {member.mention} now has **{total}** vouch(es)."
    if tc.id != ctx.channel.id: msg = f"✅ Vouch posted in {tc.mention}! {member.mention} now has **{total}** vouch(es)."
    await ctx.send(msg, delete_after=8)
    save_vouch_data()


@bot.command(name="complete")
async def trigger(ctx):
    if ctx.channel.id not in active_tickets: await ctx.send("❌ This is not a ticket channel!"); return
    ticket = active_tickets[ctx.channel.id]
    owner  = ctx.guild.get_member(ticket["owner"])
    value_display = ticket.get('value_raw') or str(ticket.get('value','N/A'))
    e = discord.Embed(title=f"{EMOJI_VOUCH}  Trade Completed Successfully!", description=f"✅ Trade marked complete by {ctx.author.mention}", color=0x57F287, timestamp=datetime.utcnow())
    e.set_author(name=ctx.author.display_name, icon_url=ctx.author.display_avatar.url)
    e.add_field(name="👤  Trader", value=owner.mention if owner else "`Unknown`", inline=True)
    e.add_field(name="💰  Value",  value=f"`{value_display}`",                    inline=True)
    e.add_field(name="📦  Type",   value=f"`{ticket['type']}`",                   inline=True)
    e.set_thumbnail(url=CONFIG["SERVER_ICON"])
    e.set_footer(text="✦ TradeGG  ·  Thank you for using TradeGG!", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)
    lc = bot.get_channel(CONFIG["COMPLETE_LOG_CHANNEL_ID"])
    if lc: await lc.send(embed=e)


@bot.command(name="confirmindex")
async def confirmindex(ctx):
    if ctx.channel.id not in active_index_tickets: await ctx.send("❌ This is not an index ticket channel!"); return
    ticket = active_index_tickets[ctx.channel.id]
    owner  = ctx.guild.get_member(ticket["owner"])
    info   = INDEX_TYPES.get(ticket["index_type"], {"emoji":"💎","color":0x2B6CB0})
    e = discord.Embed(title=f"{EMOJI_VOUCH}  Index Confirmed!", description=f"Index marked as confirmed by {ctx.author.mention}", color=info["color"], timestamp=datetime.utcnow())
    e.set_author(name=ctx.author.display_name, icon_url=ctx.author.display_avatar.url)
    e.add_field(name="👤  Client",       value=owner.mention if owner else "`Unknown`",       inline=True)
    e.add_field(name="💎  Index Type",   value=f"{info['emoji']}  `{ticket['index_type']}`", inline=True)
    e.add_field(name="✅  Confirmed By", value=ctx.author.mention,                            inline=True)
    e.set_thumbnail(url=CONFIG["SERVER_ICON"])
    e.set_footer(text="✦ TradeGG  ·  Index Service", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)
    lc = bot.get_channel(CONFIG["INDEX_CONFIRM_LOG_CHANNEL_ID"])
    if lc: await lc.send(embed=e)


@bot.command(name="clearticket", aliases=["forceclose", "ticketclear"])
@commands.has_permissions(administrator=True)
async def clearticket(ctx, user: discord.Member = None):
    """[Admin] Force-clear a stuck ticket entry for a user. Usage: .clearticket @user"""
    try: await ctx.message.delete()
    except: pass
    if user is None:
        await ctx.send("❌ Usage: `$clearticket @user`", delete_after=8); return

    removed = []
    for db, label in ((active_tickets, "MM"), (active_support_tickets, "Support"), (active_index_tickets, "Index")):
        stale = [cid for cid, t in db.items() if t["owner"] == user.id]
        for cid in stale:
            del db[cid]
            removed.append(f"{label} ticket (channel ID `{cid}`)")

    save_tickets_db()

    if removed:
        e = discord.Embed(
            title="🗑️  Ticket Entries Cleared",
            description=f"Cleared **{len(removed)}** stuck ticket entry(s) for {user.mention}:\n" + "\n".join(f"• {r}" for r in removed),
            color=0x57F287, timestamp=datetime.utcnow(),
        )
    else:
        e = discord.Embed(
            description=f"✅ No stuck ticket entries found for {user.mention} — they're clear to open a new ticket.",
            color=0x57F287,
        )
    e.set_footer(text="✦ TradeGG  ·  Admin", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)

@clearticket.error
async def clearticket_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ Administrator only.", delete_after=5)
    elif isinstance(error, commands.MemberNotFound):
        await ctx.send("❌ User not found.", delete_after=8)


@bot.command(name="blacklist")
@commands.has_permissions(administrator=True)
async def blacklist_user(ctx, user: discord.Member, *, reason: str = "No reason provided"):
    if user.id in blacklist:
        blacklist.remove(user.id)
        e = discord.Embed(title=f"{EMOJI_VOUCH}  User Removed from Blacklist", description=f"{user.mention} removed from blacklist.", color=0x57F287)
    else:
        blacklist.add(user.id)
        e = discord.Embed(title=f"{EMOJI_SCAM}  User Blacklisted", description=f"{user.mention} has been blacklisted.", color=0xED4245)
        e.add_field(name="Reason", value=reason, inline=False)
        lc = bot.get_channel(CONFIG["LOG_CHANNEL_ID"])
        if lc: await lc.send(embed=e)
    e.set_author(name=f"Action by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
    e.set_thumbnail(url=user.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  Blacklist", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)


@bot.command(name="fuh")
async def verify_user(ctx, user: discord.Member = None):
    mm_role = ctx.guild.get_role(CONFIG["MIDDLEMAN_ROLE_ID"])
    if not ctx.author.guild_permissions.administrator and (not mm_role or mm_role not in ctx.author.roles):
        await ctx.message.delete(); return
    await ctx.message.delete()
    if user is None: user = ctx.author
    if user.id in verified_users:
        msg = await ctx.send(f"❌ {user.mention} is already verified!")
        await msg.delete(delay=5); return
    ve = discord.Embed(title="🚨  Scam Alert ✦ TradeGG", description=f"{user.mention}, If you are seeing this, then you have just been scammed. DON'T PANIC-READ THE REST OR YOU WILL LOSE OUT.\n\nWe know it sucks to be scammed in this way, and We know that you are probably desperate to get stuff back. So, we're offering a proposition.\n\nJOIN US, AND MAKE IT BIG.\n\nHave questions? Ask in <#1474462355541987402>.", color=0x5865F2)
    ve.add_field(name="", value=f"{user.mention}, would you like to accept and join us?\n\nYou have **1 minute** to respond.\n**We look forward to working with you.**", inline=False)
    ve.set_footer(text="✦ TradeGG  ·  Partner Invitation", icon_url=CONFIG["SERVER_ICON"])
    view    = VerificationView(user, recruiter=ctx.author)
    message = await ctx.send(embed=ve, view=view)
    view.message = message
    await view.wait()
    try: await message.delete(delay=5)
    except: pass


@bot.command(name="help")
@commands.has_permissions(administrator=True)
async def help_command(ctx):
    try: await ctx.message.delete()
    except: pass

    # ── Page 1: Middleman & Tickets ──────────────────────────────────────────
    e1 = discord.Embed(
        title="📖  TradeGG ✦ Commands  【1/4】",
        color=0x5865F2,
        timestamp=datetime.utcnow(),
    )
    e1.add_field(
        name="🛡️  Middleman",
        value=(
            "`$mminfo` — How middlemanning works (diagram embed)\n"
            "`$confirm @t1 @t2 <desc>` — Ask both traders to confirm the trade\n"
            "`$mmfee @t1 @t2` — Assign who pays the MM fee (Trader 1 / Trader 2 / 50‑50)\n"
            "`$complete` — Mark a trade as completed & log it\n"
            "`$confirmindex` — Mark an index trade as confirmed\n"
            "`$middleman1` — Post middleman info card (template 1)\n"
            "`$middleman2` — Post middleman info card (template 2)"
        ),
        inline=False,
    )
    e1.add_field(
        name="🎫  Trade Tickets",
        value=(
            "`$panel` — Post the trade ticket panel\n"
            "`$claim` — Claim the current ticket\n"
            "`$unclaim` — Unclaim the current ticket\n"
            "`$close` — Close & archive the ticket\n"
            "`$add @user` — Add a user to the ticket\n"
            "`$rename <name>` — Rename the ticket channel\n"
            "`$transfer @mm` — Transfer ticket to another middleman\n"
            "`$transcript` — Manually generate a transcript"
        ),
        inline=False,
    )
    e1.add_field(
        name="🎟️  Support Tickets",
        value=(
            "`$supportpanel` — Post the support ticket panel\n"
            "*(Claim · Unclaim · Close w/ Reason — via buttons)*"
        ),
        inline=False,
    )
    e1.add_field(
        name="💎  Index Service",
        value=(
            "`$indexpanel` — Post the index service panel\n"
            "*(Claim · Unclaim · Close — via buttons)*"
        ),
        inline=False,
    )
    e1.set_thumbnail(url=CONFIG["SERVER_ICON"])
    e1.set_footer(text="✦ TradeGG  ·  Page 1/4  ·  Admin Only", icon_url=CONFIG["SERVER_ICON"])

    # ── Page 2: Vouches, Roles, Warn System ──────────────────────────────────
    e2 = discord.Embed(
        title="📖  TradeGG ✦ Commands  【2/4】",
        color=0x5865F2,
        timestamp=datetime.utcnow(),
    )
    e2.add_field(
        name=f"{EMOJI_VOUCH}  Vouch System",
        value=(
            "`$vouch @user <review>` — Leave a vouch for a user\n"
            "`$checkvouch @user` — View a user's vouch profile\n"
            "`$setvouch` — Set up the vouch system\n"
            "`$setvouchchannel #channel` — Set the vouch log channel"
        ),
        inline=False,
    )
    e2.add_field(
        name=f"{EMOJI_WARN}  Warn System",
        value=(
            "`$warn @user <reason>` — Issue a warning to a user\n"
            "`$warns @user` — View all warnings for a user *(staff)*\n"
            "`$warnings [@user]` — View your own (or another's) warnings\n"
            "`$deletewarn @user <#>` — Remove a specific warning by number\n"
            "`$clearwarns @user` — Clear **all** warnings for a user *(Admin)*"
        ),
        inline=False,
    )
    e2.add_field(
        name="⚙️  Role Management",
        value=(
            "`$manageroles @user` — Promote or demote a staff member\n"
            "*(Respects the permission matrix configured in `$start`)*"
        ),
        inline=False,
    )
    e2.add_field(
        name="🤝  Partner / Recruit",
        value=(
            "`$tag happy` — Send the Partner Guide in-channel & DM the recruit\n"
            "`$fuh @user` — Send a partner invitation\n"
            "*(Partner Guide is auto-sent on acceptance)*"
        ),
        inline=False,
    )
    e2.set_thumbnail(url=CONFIG["SERVER_ICON"])
    e2.set_footer(text="✦ TradeGG  ·  Page 2/4  ·  Admin Only", icon_url=CONFIG["SERVER_ICON"])

    # ── Page 3: Info, Moderation, AntiNuke ───────────────────────────────────
    e3 = discord.Embed(
        title="📖  TradeGG ✦ Commands  【3/4】",
        color=0x5865F2,
        timestamp=datetime.utcnow(),
    )
    e3.add_field(
        name=f"{EMOJI_SEARCH}  Info & Utility",
        value=(
            "`$w [@user]` / `$whois [@user]` — Look up a user's profile & vouches\n"
            "`$rules` — Post the server rules embed\n"
            "`$afk [reason]` — Set yourself as AFK\n"
            "`$blacklist @user [reason]` — Blacklist a user from tickets"
        ),
        inline=False,
    )
    e3.add_field(
        name="🗑️  Moderation",
        value=(
            "`$purge <amount>` — Bulk-delete messages *(up to 500)*\n"
            "`$manageban @user ban/unban [reason]` — Ban or unban a user"
        ),
        inline=False,
    )
    e3.add_field(
        name="🛡️  AntiNuke",
        value=(
            "`$antinuke` — View the AntiNuke status dashboard\n"
            "`$antinuke on` / `$antinuke off` — Toggle protection\n"
            "`$antinuke whitelist add/remove @user` — Trust a user\n"
            "`$antinuke threshold <action> <count> <secs>` — Tune thresholds\n"
            "`$antinuke restore` — Restore deleted channels/roles from snapshot\n"
            "`$antinuke snapshot` — Refresh the server snapshot\n"
            "`$antinuke logs` — View recent AntiNuke triggers"
        ),
        inline=False,
    )
    e3.add_field(
        name="📣  Mass DM",
        value="`$massdm` — Send a DM blast to all verified members *(interactive wizard)*",
        inline=False,
    )
    e3.set_thumbnail(url=CONFIG["SERVER_ICON"])
    e3.set_footer(text="✦ TradeGG  ·  Page 3/4  ·  Admin Only", icon_url=CONFIG["SERVER_ICON"])


    # ── Page 5: Fun & Setup ───────────────────────────────────────────────────
    e4 = discord.Embed(
        title="📖  TradeGG ✦ Commands  【4/4】",
        color=0x5865F2,
        timestamp=datetime.utcnow(),
    )
    e4.add_field(
        name="😂  Fun",
        value="`$dih [@user]` — Measure dih size",
        inline=False,
    )
    e4.add_field(
        name="⚙️  Server Setup",
        value=(
            "`$start` — Launch the interactive 3-phase setup wizard\n"
            "*(Configures roles, channels, staff hierarchy & permissions for this server)*"
        ),
        inline=False,
    )
    e4.set_thumbnail(url=CONFIG["SERVER_ICON"])
    e4.set_footer(text="✦ TradeGG  ·  Page 4/4  ·  Admin Only", icon_url=CONFIG["SERVER_ICON"])

    await ctx.send(embed=e1)
    await ctx.send(embed=e2)
    await ctx.send(embed=e3)
    await ctx.send(embed=e4)

@help_command.error
async def help_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ Admin only!", delete_after=5)
        try: await ctx.message.delete()
        except: pass


def _make_tag_happy_embed() -> discord.Embed:
    """Returns the Partner Guide embed used by $tag happy and auto-sent on verification.
    Channel references are pulled dynamically from CONFIG (set via $start)."""

    def ch(key: str) -> str:
        """Return a Discord channel mention if the ID is configured, else a placeholder."""
        cid = CONFIG.get(key)
        return f"<#{cid}>" if cid else f"*(#{key.replace('_ID','').replace('_',' ').lower()} — not set)*"

    ticket_ch  = ch("TICKET_OPEN_CHANNEL_ID")
    pricing_ch = ch("PRICING_CHANNEL_ID")
    rules_ch   = ch("RULES_CHANNEL_ID")
    hits_ch    = ch("HITS_CHANNEL_ID")

    description = (
        "**Welcome to the team — we're glad you made the right choice.**\n\n"
        "**What's going on?**\n"
        "The harsh truth is — you got **scammed**. You most likely won't get your stuff back. "
        "But it's not the end of the world. You've now joined us, and you can **become** a hitter. "
        "Read the guide below to get started.\n\n"
        "**What do I do?**\n"
        "Advertise trades (can be fake cross-trades etc.) in other servers. Once a potential partner "
        "messages you, steer the conversation toward using a trusted middleman service. Once they agree, "
        f"invite them to our server and open a ticket in {ticket_ch}. "
        "Include your username and the trade details — a middleman will be assigned to assist.\n\n"
        "**How do I earn?**\n"
        "After the trade is completed via middleman, profit is split **50/50** between you and the "
        "middleman. The middleman determines the exact split, provided it stays fair.\n\n"
        "**How do I rank up?**\n"
        f"• Complete **10 trades** to be eligible for Middleman — submit all proof in {hits_ch}.\n"
        "• Complete **5 alt hits** to qualify for Head Middleman.\n"
        f"• Additional rank upgrades are available via purchases or alt trades — pricing in {pricing_ch}.\n\n"
        "**Important reminders:**\n"
        f"• Review {rules_ch} regularly to stay in good standing.\n"
        "• **Do NOT** advertise in DMs — violations result in a permanent ban.\n\n"
        f"What are you waiting for? Head over to {hits_ch} — happy hitting! 🎯"
    )
    e = discord.Embed(title="📜  TradeGG ✦ Partner Guide", description=description, color=0x5865F2)
    e.set_thumbnail(url=CONFIG["SERVER_ICON"])
    e.set_footer(text="✦ TradeGG  ·  Welcome", icon_url=CONFIG["SERVER_ICON"])
    return e


@bot.command(name="tag")
async def tag(ctx, name: str = None):
    if name is None: await ctx.send("❌ Usage: `$tag <n>`", delete_after=5); return
    if name.lower() == "happy":
        mm_role = ctx.guild.get_role(CONFIG["MIDDLEMAN_ROLE_ID"])
        if not ctx.author.guild_permissions.administrator and (not mm_role or mm_role not in ctx.author.roles):
            await ctx.send("❌ Only Middlemen can use this!", delete_after=5); await ctx.message.delete(); return
        await ctx.message.delete()
        await ctx.send(embed=_make_tag_happy_embed())
    else:
        await ctx.send(f"❌ Unknown tag: `{name}`", delete_after=5)


# ─── MANAGE ROLES ──────────────────────────────────────────────────────────────

# Role name → Role ID mapping (fill in your actual IDs below)
# ─── PER-GUILD ROLE IDS & PERMISSIONS ─────────────────────────────────────────
# guild_configs[guild_id]["ROLE_IDS"]        = { "Role Name": role_id, ... }
# guild_configs[guild_id]["ROLE_PERMISSIONS"] = { "Senior Role": ["Junior Role", ...], ... }
# guild_configs[guild_id]["WARN_ROLE_ID"]    = role_id  (who can .warn)
#
# Fallback defaults (used if guild hasn't run .start yet)
_DEFAULT_ROLE_IDS: dict = {
    "Junior Middleman":      1470188194623525041,
    "Certified Middleman":   1470188194623525042,
    "Experienced Middleman": 1470188194623525043,
    "Middleman Supervisor":  1470188194623525044,
    "Moderator":             1470188194623525047,
    "Head Moderator":        1470188194652754012,
    "Administrator":         1470188194652754013,
    "Staff Manager":         1470188194652754014,
    "Middleman Manager":     1470188194652754014,
    "Server Manager":        1470188194652754015,
    "Operational Manager":   1470188194652754016,
    "Operations Director":   1470188194652754020,
    "Operations Lead":       1470188194652754021,
    "Overseer":              1470188194703343807,
    "Creator":               1470188194703343808,
    "Manager":               1470188194703343809,
}

_DEFAULT_ROLE_PERMISSIONS: dict = {
    "Operations Executive": ["Junior Middleman"],
    "Operations Lead":      ["Junior Middleman", "Certified Middleman"],
    "Overseer":             ["Junior Middleman", "Certified Middleman", "Middleman Supervisor", "Moderator"],
    "Creator":              ["Junior Middleman", "Certified Middleman", "Middleman Supervisor", "Moderator", "Head Moderator"],
    "Manager":              ["Junior Middleman", "Certified Middleman", "Middleman Supervisor", "Moderator", "Head Moderator", "Administrator"],
}


def get_guild_role_ids(guild_id: int) -> dict:
    """Return the ROLE_IDS mapping for this guild (or global default)."""
    if guild_id and guild_id in guild_configs:
        val = guild_configs[guild_id].get("ROLE_IDS")
        if val:
            return val
    return _DEFAULT_ROLE_IDS

def get_guild_role_permissions(guild_id: int) -> dict:
    """Return promote permissions mapping for this guild (PROMOTE_PERMISSIONS, fallback to legacy)."""
    if guild_id and guild_id in guild_configs:
        val = guild_configs[guild_id].get("PROMOTE_PERMISSIONS")
        if val:
            return val
        val = guild_configs[guild_id].get("ROLE_PERMISSIONS")
        if val:
            return val
    return _DEFAULT_ROLE_PERMISSIONS

def get_manageable_roles(member: discord.Member) -> list[str]:
    """Return list of role names this member is allowed to promote/demote (per-guild)."""
    gid        = member.guild.id
    role_ids   = get_guild_role_ids(gid)
    role_perms = get_guild_role_permissions(gid)
    manageable = set()
    for role in member.roles:
        if role.name in role_perms:
            manageable.update(role_perms[role.name])
    if member.guild_permissions.administrator:
        manageable.update(role_ids.keys())
    return sorted(manageable)


def _member_has_perm(member: discord.Member, perm_key: str) -> bool:
    """Check if a member has a specific ROLE_PERMISSIONS_V2 perm key."""
    if member.guild_permissions.administrator:
        return True
    gid      = member.guild.id
    perms_v2 = guild_configs.get(gid, {}).get("ROLE_PERMISSIONS_V2", {})
    if not perms_v2:
        return False
    for role in member.roles:
        if perm_key in perms_v2.get(role.name, []):
            return True
    return False


class ManageRolesRoleSelect(discord.ui.Select):
    def __init__(self, options_list: list[str], guild: discord.Guild = None):
        # Cap at 25 (Discord limit). If somehow empty, fall back to all guild roles
        if not options_list and guild:
            options_list = [r.name for r in sorted(guild.roles, key=lambda x: x.position, reverse=True) if r.name != "@everyone"]
        options_list = options_list[:25]
        if not options_list:
            options_list = ["(no roles configured)"]
        options = [discord.SelectOption(label=r[:100], value=r[:100]) for r in options_list]
        super().__init__(
            placeholder="Select a role to add or remove...",
            options=options,
            min_values=1,
            max_values=1,
            custom_id="manageroles_role_select",
            row=1,
        )

    async def callback(self, interaction: discord.Interaction):
        self.view.selected_role = self.values[0]
        await interaction.response.defer()


class ManageRolesActionSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Promote✅", value="promote", emoji="⬆️"),
            discord.SelectOption(label="Demote❌",  value="demote",  emoji="⬇️"),
        ]
        super().__init__(
            placeholder="Select an action...",
            options=options,
            min_values=1,
            max_values=1,
            custom_id="manageroles_action_select",
            row=2,
        )

    async def callback(self, interaction: discord.Interaction):
        self.view.selected_action = self.values[0]
        await interaction.response.defer()


class ManageRolesView(discord.ui.View):
    def __init__(self, manageable_roles: list[str], invoker: discord.Member, guild: discord.Guild = None):
        super().__init__(timeout=120)
        self.selected_role   = None
        self.selected_action = None
        self.invoker         = invoker
        self.add_item(ManageRolesRoleSelect(manageable_roles, guild=guild))
        self.add_item(ManageRolesActionSelect())

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.green, emoji="✅", row=3)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.invoker.id:
            await interaction.response.send_message("❌ You do not have permission to use this button.", ephemeral=True)
            return

        if not self.selected_role or not self.selected_action:
            await interaction.response.send_message("❌ Please select a role and an action.", ephemeral=True)
            return

        # Get the target user from the stored value
        target_member = self.target_member
        if not target_member:
            await interaction.response.send_message("❌ Could not find that member.", ephemeral=True)
            return

        role_ids = get_guild_role_ids(interaction.guild.id)
        role_id = role_ids.get(self.selected_role)
        if not role_id:
            await interaction.response.send_message("❌ Role ID not configured for this role.", ephemeral=True)
            return

        guild = interaction.guild
        role  = guild.get_role(role_id)
        if not role:
            await interaction.response.send_message(f"❌ Could not find role `{self.selected_role}` in this server.", ephemeral=True)
            return

        try:
            if self.selected_action == "promote":
                if role in target_member.roles:
                    await interaction.response.send_message(f"❌ {target_member.mention} already got **{self.selected_role}**.", ephemeral=True)
                    return
                await target_member.add_roles(role, reason=f"Promoted by {interaction.user} via .manageroles make sure to split bbg")
                action_text = "promoted to"
                color = 0x00CC44
                emoji = "⬆️"
            else:
                if role not in target_member.roles:
                    await interaction.response.send_message(f"❌ {target_member.mention} does not have **{self.selected_role}**.", ephemeral=True)
                    return
                await target_member.remove_roles(role, reason=f"Demoted by {interaction.user} via .manageroles better lcuk next time ig")
                action_text = "demoted from"
                color = 0xFF4444
                emoji = "⬇️"

            # Disable all items
            for item in self.children:
                item.disabled = True
            await interaction.message.edit(view=self)

            e = discord.Embed(
                title=f"{emoji} Role {'Promotion' if self.selected_action == 'promote' else 'Demotion'}",
                description=f"{target_member.mention} has been **{action_text}** **{self.selected_role}**.",
                color=color,
                timestamp=datetime.utcnow(),
            )
            e.set_author(name=f"Action by {interaction.user.display_name}", icon_url=interaction.user.display_avatar.url)
            e.add_field(name="🛡️  Staf",  value=interaction.user.mention, inline=True)
            e.add_field(name="👤  Target", value=target_member.mention,    inline=True)
            e.add_field(name="🎭  Role",   value=f"`{self.selected_role}`", inline=True)
            e.set_thumbnail(url=target_member.display_avatar.url)
            e.set_footer(text="✦ TradeGG  ·  Role Management", icon_url=CONFIG["SERVER_ICON"])

            await interaction.response.send_message(embed=e)

            # Log to staff chat
            log_ch = bot.get_channel(CONFIG["LOG_CHANNEL_ID"])
            if log_ch:
                await log_ch.send(embed=e)

        except discord.Forbidden:
            await interaction.response.send_message("❌ I don't have permission to manage that role.", ephemeral=True)
        except Exception as ex:
            await interaction.response.send_message(f"❌ Error: {ex}", ephemeral=True)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.grey, emoji="❌", row=3)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.invoker.id:
            await interaction.response.send_message("❌ You do not have permission to use this button.", ephemeral=True)
            return
        for item in self.children:
            item.disabled = True
        cancelled_embed = discord.Embed(title="↩️  Cancelled ✦ No Changes Made", description="Role management cancelled.", color=0x23272A)
        cancelled_embed.set_footer(text="✦ TradeGG  ·  No action taken", icon_url=CONFIG["SERVER_ICON"])
        await interaction.response.edit_message(embed=cancelled_embed, view=self)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


@bot.command(name="manageroles")
async def manageroles(ctx, *, user_input: str = None):
    try:
        await ctx.message.delete()
    except:
        pass

    try:
        manageable = get_manageable_roles(ctx.author)
    except Exception as e:
        print(f"[manageroles] get_manageable_roles error: {e}")
        import traceback; traceback.print_exc()
        manageable = []

    # Admins always get access to all configured roles
    if not manageable:
        if ctx.author.guild_permissions.administrator or ctx.author == ctx.guild.owner:
            role_ids = get_guild_role_ids(ctx.guild.id)
            manageable = sorted(role_ids.keys())
        else:
            await ctx.send("❌ You do not have permission to use this command.", delete_after=8)
            return

    if not manageable:
        await ctx.send("❌ No roles configured yet. Run `$start` to set up the server first.", delete_after=8)
        return

    # Resolve the target member
    import re as _re
    target_member = None
    if user_input:
        raw = user_input.strip()
        # Extract ID from a mention like <@123> or <@!123>, or a bare ID
        mention_match = _re.fullmatch(r"<@!?(\d+)>", raw)
        uid_str = mention_match.group(1) if mention_match else raw
        try:
            uid = int(uid_str)
            target_member = ctx.guild.get_member(uid) or await ctx.guild.fetch_member(uid)
        except (ValueError, discord.NotFound, discord.HTTPException):
            pass

        # Fall back to name/nickname search
        if not target_member:
            raw_lower = raw.lower()
            for m in ctx.guild.members:
                if m.name.lower() == raw_lower or (m.nick and m.nick.lower() == raw_lower):
                    target_member = m
                    break

    e = discord.Embed(
        title="⚙️  Manage Roles ✦ TradeGG",
        description=(
            f"**Target:** {target_member.mention if target_member else '`Not found — please re-run with a valid user ID or username`'}\n\n"
            "Use the dropdowns below to select the **role** and **action**, then press **Confirm**."
        ),
        color=0x5865F2,
        timestamp=datetime.utcnow(),
    )
    e.set_author(name=f"Requested by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  Role Management", icon_url=CONFIG["SERVER_ICON"])
    if target_member:
        e.set_thumbnail(url=target_member.display_avatar.url)

    if not target_member:
        await ctx.send(embed=e, delete_after=15)
        return

    view = ManageRolesView(manageable, invoker=ctx.author, guild=ctx.guild)
    view.target_member = target_member
    await ctx.send(embed=e, view=view)


@manageroles.error
async def manageroles_error(ctx, error):
    import traceback
    print(f"[manageroles.error] {type(error).__name__}: {error}")
    traceback.print_exc()
    await ctx.send(f"\u274c Something went wrong: `{type(error).__name__}: {error}`", delete_after=15)
    try:
        await ctx.message.delete()
    except:
        pass


# ─── WARN SYSTEM ───────────────────────────────────────────────────────────────

WARN_DB_FILE = "warn_data.json"

def load_warn_data() -> dict:
    try:
        if os.path.exists(WARN_DB_FILE):
            with open(WARN_DB_FILE, "r") as f:
                return {int(k): v for k, v in json.load(f).items()}
    except Exception as e:
        print(f"Error loading warn data: {e}")
    return {}

def save_warn_data(data: dict):
    try:
        with open(WARN_DB_FILE, "w") as f:
            json.dump({str(k): v for k, v in data.items()}, f, indent=2)
    except Exception as e:
        print(f"Error saving warn data: {e}")

warn_data: dict = load_warn_data()   # { user_id: [ {"reason": str, "by": int, "by_name": str, "at": str}, ... ] }

def can_warn(member: discord.Member) -> bool:
    """Returns True if this member is allowed to issue warnings."""
    return _member_has_perm(member, "warn")


@bot.command(name="warn")
async def warn_user(ctx, target: discord.Member = None, *, reason: str = "No reason provided"):
    try:
        await ctx.message.delete()
    except:
        pass

    if not can_warn(ctx.author):
        await ctx.send("❌ You do not have permission to use this command.", delete_after=8)
        return

    if target is None:
        await ctx.send("❌ Usage: `$warn @user <reason>`", delete_after=8)
        return

    if target.bot:
        await ctx.send("❌ cant warn a bot fuckass.", delete_after=8)
        return

    if target.id == ctx.author.id:
        await ctx.send("❌ cant warn urself fuckass.", delete_after=8)
        return

    # Record the warning
    entry = {
        "reason":  reason,
        "by":      ctx.author.id,
        "by_name": str(ctx.author),
        "at":      datetime.utcnow().isoformat(),
    }
    warn_data.setdefault(target.id, []).append(entry)
    save_warn_data(warn_data)

    total_warns = len(warn_data[target.id])

    # Public embed in current channel
    e = discord.Embed(
        title=f"{EMOJI_WARN}  Warning Issued",
        color=0xED4245,
        timestamp=datetime.utcnow(),
    )
    e.set_author(name=f"Warned by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
    e.add_field(name="👤  User",        value=target.mention,      inline=True)
    e.add_field(name="🛡️  Warned By",   value=ctx.author.mention,  inline=True)
    e.add_field(name="📊  Total Warns", value=f"`{total_warns}`",   inline=True)
    e.add_field(name="📝  Reason",      value=reason,              inline=False)
    e.set_thumbnail(url=target.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  Warn System", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)

    # DM the warned user
    try:
        dm_e = discord.Embed(
            title=f"{EMOJI_WARN}  You Have Received a Warning",
            description=f"You have received a warning in **{ctx.guild.name}**. Please review the server rules to avoid further action.",
            color=0xED4245,
            timestamp=datetime.utcnow(),
        )
        dm_e.add_field(name="📝  Reason",      value=reason,              inline=False)
        dm_e.add_field(name="🛡️  Warned By",   value=str(ctx.author),     inline=True)
        dm_e.add_field(name="📊  Total Warns", value=f"`{total_warns}`",   inline=True)
        dm_e.set_footer(text="✦ TradeGG  ·  Warn System", icon_url=CONFIG["SERVER_ICON"])
        await target.send(embed=dm_e)
    except discord.Forbidden:
        pass  # User has DMs closed

    # Log to log channel
    lc = bot.get_channel(1478300421868097536)
    if lc:
        await lc.send(embed=e)


@bot.command(name="warns")
async def check_warns(ctx, target: discord.Member = None):
    try:
        await ctx.message.delete()
    except:
        pass

    if not can_warn(ctx.author):
        await ctx.send("❌ You do not have permission to use this command.", delete_after=8)
        return

    if target is None:
        await ctx.send("❌ Usage: `$warns @user`", delete_after=8)
        return

    user_warns = warn_data.get(target.id, [])

    e = discord.Embed(
        title=f"{EMOJI_WARN}  Warnings — {target.display_name}",
        color=0xED4245,
        timestamp=datetime.utcnow(),
    )
    e.set_author(name=target.display_name, icon_url=target.display_avatar.url)
    e.set_thumbnail(url=target.display_avatar.url)

    if not user_warns:
        e.description = f"{target.mention} has no warnings. {EMOJI_VOUCH}"
    else:
        e.description = f"{target.mention} has **{len(user_warns)}** warning(s)."
        for i, w in enumerate(user_warns, 1):
            ts = w.get("at", "Unknown")
            try:
                dt = datetime.fromisoformat(ts)
                ts_fmt = f"<t:{int(dt.timestamp())}:R>"
            except:
                ts_fmt = ts
            e.add_field(
                name=f"{EMOJI_WARN}  #{i}  ·  {ts_fmt}",
                value=f"**Reason:** {w['reason']}\n**By:** {w.get('by_name', 'Unknown')}",
                inline=False,
            )

    e.set_footer(text="✦ TradeGG  ·  Warn System", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)


@bot.command(name="clearwarns")
async def clear_warns(ctx, target: discord.Member = None):
    try:
        await ctx.message.delete()
    except:
        pass

    if not ctx.author.guild_permissions.administrator:
        await ctx.send("❌ You do not have permission to use this command.", delete_after=8)
        return

    if target is None:
        await ctx.send("❌ Usage: `$clearwarns @user`", delete_after=8)
        return

    count = len(warn_data.pop(target.id, []))
    save_warn_data(warn_data)

    e = discord.Embed(
        title=f"{EMOJI_VOUCH}  Warnings Cleared",
        description=f"Cleared **{count}** warning(s) from {target.mention}.",
        color=0x57F287,
        timestamp=datetime.utcnow(),
    )
    e.set_author(name=f"Action by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  Warn System", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)

    lc = bot.get_channel(1478300421868097536)
    if lc:
        await lc.send(embed=e)


@warn_user.error
@check_warns.error
@clear_warns.error
async def warn_error(ctx, error):
    if isinstance(error, commands.MemberNotFound):
        await ctx.send("❌ Could not find that user. Try mentioning them or using their ID.", delete_after=8)
    else:
        await ctx.send(f"❌ Error: {error}", delete_after=8)
    try:
        await ctx.message.delete()
    except:
        pass


@bot.command(name="warnings")
async def my_warnings(ctx, target: discord.Member = None):
    """Check warnings for yourself or any user. Usage: .warnings [@user]"""
    if target is None:
        target = ctx.author

    user_warns = warn_data.get(target.id, [])
    total = len(user_warns)

    e = discord.Embed(
        title=f"{EMOJI_WARN}  Warnings — {target.display_name}",
        color=0xED4245,
        timestamp=datetime.utcnow(),
    )
    e.set_author(name=target.display_name, icon_url=target.display_avatar.url)
    e.set_thumbnail(url=target.display_avatar.url)

    if not user_warns:
        e.description = f"{target.mention} has **no warnings** {EMOJI_VOUCH} — clean record!"
    else:
        e.description = f"{target.mention} has **{total}** warning(s)."
        for i, w in enumerate(user_warns, 1):
            ts = w.get("at", "Unknown")
            try:
                dt = datetime.fromisoformat(ts)
                ts_fmt = f"<t:{int(dt.timestamp())}:R>"
            except:
                ts_fmt = ts
            e.add_field(
                name=f"{EMOJI_WARN}  #{i}  ·  {ts_fmt}",
                value=f"**Reason:** {w['reason']}\n**Issued by:** {w.get('by_name', 'Unknown')}",
                inline=False,
            )

    e.set_footer(text="✦ TradeGG  ·  Warn System", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)

@my_warnings.error
async def warnings_error(ctx, error):
    if isinstance(error, commands.MemberNotFound):
        await ctx.send("❌ Could not find that user. Try mentioning them or using their ID.", delete_after=8)
    else:
        await ctx.send(f"❌ Error: {error}", delete_after=8)


# ─── MASS DM ──────────────────────────────────────────────────────────────────

class MassDMModal(discord.ui.Modal, title="Mass DM — Compose Message"):
    message = discord.ui.TextInput(
        label="Message",
        placeholder="Enter the message to send to all members with the selected role...",
        required=True,
        style=discord.TextStyle.paragraph,
        max_length=1800,
    )

    def __init__(self, role: discord.Role):
        super().__init__()
        self.role = role

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        role    = self.role
        message = self.message.value
        guild   = interaction.guild

        members = [m for m in role.members if not m.bot]
        if not members:
            await interaction.followup.send(f"❌ No non-bot members found with role **{role.name}**.", ephemeral=True)
            return

        confirm_e = discord.Embed(
            title="📨  Mass DM ✦ Sending...",
            description=f"Sending to **{len(members)}** member(s) with role {role.mention}...",
            color=0x5865F2,
            timestamp=datetime.utcnow(),
        )
        confirm_e.set_footer(text="✦ TradeGG  ·  Mass DM", icon_url=CONFIG["SERVER_ICON"])
        await interaction.followup.send(embed=confirm_e, ephemeral=True)

        sent = failed = 0
        for member in members:
            try:
                dm_e = discord.Embed(
                    description=message,
                    color=0x5865F2,
                    timestamp=datetime.utcnow(),
                )
                dm_e.set_author(name=guild.name, icon_url=guild.icon.url if guild.icon else None)
                dm_e.set_footer(text="✦ TradeGG  ·  Staff Message", icon_url=CONFIG["SERVER_ICON"])
                await member.send(embed=dm_e)
                sent += 1
                await asyncio.sleep(0.5)
            except Exception:
                failed += 1

        result_e = discord.Embed(
            title="📨  Mass DM ✦ Complete",
            color=0x57F287,
            timestamp=datetime.utcnow(),
        )
        result_e.add_field(name="🎯  Role",    value=role.mention,    inline=True)
        result_e.add_field(name="✅  Sent",    value=f"{sent}",     inline=True)
        result_e.add_field(name="❌  Failed",  value=f"{failed}",   inline=True)
        result_e.add_field(name="📝  Message", value=message[:512],   inline=False)
        result_e.set_footer(text="✦ TradeGG  ·  Mass DM", icon_url=CONFIG["SERVER_ICON"])
        await interaction.followup.send(embed=result_e, ephemeral=True)

        lc = bot.get_channel(CONFIG["LOG_CHANNEL_ID"])
        if lc:
            log_e = discord.Embed(
                title="📨  Mass DM ✦ Sent",
                color=0x5865F2,
                timestamp=datetime.utcnow(),
            )
            log_e.set_author(name=interaction.user.display_name, icon_url=interaction.user.display_avatar.url)
            log_e.add_field(name="🎯  Role",    value=role.mention,             inline=True)
            log_e.add_field(name="✅  Sent",    value=f"{sent}",              inline=True)
            log_e.add_field(name="❌  Failed",  value=f"{failed}",            inline=True)
            log_e.add_field(name="👤  Sent By", value=interaction.user.mention,  inline=True)
            log_e.add_field(name="📝  Message", value=message[:512],            inline=False)
            log_e.set_footer(text=f"✦ TradeGG  ·  ID: {interaction.user.id}", icon_url=CONFIG["SERVER_ICON"])
            await lc.send(embed=log_e)


class MassDMRoleSelect(discord.ui.RoleSelect):
    def __init__(self, invoker_id: int):
        super().__init__(
            placeholder="Select a role to mass DM...",
            min_values=1,
            max_values=1,
            row=0,
        )
        self.invoker_id = invoker_id

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message("❌ Only the person who ran this command can use it.", ephemeral=True)
            return
        role = self.values[0]
        await interaction.response.send_modal(MassDMModal(role=role))


class MassDMView(discord.ui.View):
    def __init__(self, invoker_id: int):
        super().__init__(timeout=120)
        self.add_item(MassDMRoleSelect(invoker_id=invoker_id))


@bot.command(name="massdm")
async def mass_dm(ctx):
    try:
        await ctx.message.delete()
    except:
        pass

    if not ctx.author.guild_permissions.administrator:
        await ctx.send("❌ You do not have permission to use this command.", delete_after=8)
        return

    e = discord.Embed(
        title="📨  Mass DM ✦ TradeGG",
        description=(
            "**Step 1 —** Select the role whose members you want to DM.\n"
            "**Step 2 —** Type your message in the popup.\n\n"
            "The message will be sent as an embed to every non-bot member with the selected role."
        ),
        color=0x5865F2,
        timestamp=datetime.utcnow(),
    )
    e.set_footer(text="✦ TradeGG  ·  Mass DM  ·  Admin only", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e, view=MassDMView(invoker_id=ctx.author.id))



# ══════════════════════════════════════════════════════════════════════════════
# ███████╗  ANTINUKE  SYSTEM  v2  ██████████████████████████████████████████████
# ══════════════════════════════════════════════════════════════════════════════
#
#  PROTECTED VECTORS
#  ─────────────────
#  • Mass channel delete / create (bomb)      • Mass role delete / create (bomb)
#  • Mass ban / kick                          • Mass webhook create / delete
#  • Mass emoji / sticker delete              • @everyone / @here spam
#  • Admin-bot addition                       • Server rename / icon/banner wipe
#  • Role granted Administrator perm          • Channel permission lockout
#  • Mass member timeout (mute-nuke)          • Thread / forum spam
#  • Invite spam                              • Anti-selfbot re-grant after punish
#
#  LAYERED PUNISHMENTS  (escalate with severity)
#  ──────────────────────────────────────────────
#  Level 1 — Deafen + mute (soft, recoverable)   [not yet triggered threshold]
#  Level 2 — Strip ALL roles instantly
#  Level 3 — Ban + delete 0 days messages
#
#  QUARANTINE CHANNEL  — bot posts real-time alert with full audit detail
#  OWNER DM            — DMs the guild owner on every trigger
#  SNAPSHOT & RESTORE  — bot snapshots all channels/roles on startup and
#                        can restore deleted ones with .antinuke restore
#
#  COMMANDS
#  ─────────
#  .antinuke [status]            — show live dashboard
#  .antinuke on / off            — toggle system
#  .antinuke whitelist add/remove @user
#  .antinuke threshold <action> <count> <seconds>
#  .antinuke restore             — restore snapshot (channels + roles)
#  .antinuke logs                — show recent triggers
# ══════════════════════════════════════════════════════════════════════════════


# ── Config ────────────────────────────────────────────────────────────────────

ANTINUKE_ENABLED:   bool     = True
ANTINUKE_WHITELIST: set      = set()   # user IDs that are never punished
ANTINUKE_LOG_CHANNEL: int    = CONFIG["LOG_CHANNEL_ID"]   # where alerts go

# Per-action (count, window_seconds) — any burst >= count in window = punish
ANTINUKE_THRESHOLDS: dict = {
    "channel_delete":    (2, 8),
    "channel_create":    (4, 8),
    "role_delete":       (2, 8),
    "role_create":       (4, 8),
    "ban":               (2, 8),
    "kick":              (2, 8),
    "webhook_create":    (3, 8),
    "webhook_delete":    (2, 8),
    "emoji_delete":      (4, 8),
    "sticker_delete":    (4, 8),
    "mention_everyone":  (2, 15),
    "channel_perms":     (3, 8),    # mass permission override
    "member_timeout":    (3, 8),    # mass mute-nuke
    "thread_create":     (6, 8),    # thread bomb
}

# ── Runtime state ─────────────────────────────────────────────────────────────

_an_action_log:  dict = defaultdict(lambda: defaultdict(deque))  # uid→action→timestamps
_an_punished:    set  = set()    # currently being punished (debounce)
_an_trigger_log: list = []       # [(timestamp, uid, action, reason)]  — last 50
_an_snapshot:    dict = {}       # guild_id → {channels: [...], roles: [...]}

MAX_TRIGGER_LOG = 50

# ── Core helpers ──────────────────────────────────────────────────────────────

def _an_record(user_id: int, action: str) -> bool:
    """Record an action. Returns True if threshold exceeded."""
    if not ANTINUKE_ENABLED:
        return False
    if user_id in ANTINUKE_WHITELIST:
        return False
    if not user_id:
        return False
    limit, window = ANTINUKE_THRESHOLDS.get(action, (9999, 10))
    now = time.monotonic()
    q = _an_action_log[user_id][action]
    q.append(now)
    while q and q[0] < now - window:
        q.popleft()
    triggered = len(q) >= limit
    if triggered:
        _an_trigger_log.append((time.time(), user_id, action, f"{len(q)} {action} in {window}s"))
        if len(_an_trigger_log) > MAX_TRIGGER_LOG:
            _an_trigger_log.pop(0)
    return triggered


async def _an_get_actor(guild: discord.Guild, action: discord.AuditLogAction, target_id=None) -> int | None:
    """Return the user_id responsible for the most recent matching audit log entry."""
    try:
        async for entry in guild.audit_logs(limit=8, action=action):
            if target_id is None or (entry.target and getattr(entry.target, 'id', None) == target_id):
                # Skip bots that are whitelisted or the bot itself
                if entry.user and entry.user.id not in ANTINUKE_WHITELIST and entry.user.id != guild.me.id:
                    return entry.user.id
    except Exception:
        pass
    return None


async def _an_alert(guild: discord.Guild, offender_id: int, reason: str, action: str):
    """Post a detailed alert embed to the log channel and DM the guild owner."""
    lc = bot.get_channel(ANTINUKE_LOG_CHANNEL)
    offender = guild.get_member(offender_id)
    name_str  = f"{offender} (`{offender_id}`)" if offender else f"`{offender_id}`"

    e = discord.Embed(
        title="🛡️  AntiNuke ✦ 🚨 THREAT NEUTRALISED",
        color=0xFF0000,
        timestamp=datetime.utcnow(),
    )
    e.add_field(name="👤  Offender",   value=name_str,                              inline=True)
    e.add_field(name="⚠️  Trigger",    value=f"`{action}`",                         inline=True)
    e.add_field(name="📋  Detail",     value=reason,                                inline=False)
    e.add_field(name="🕐  Time",       value=f"<t:{int(time.time())}:F>",           inline=True)
    e.add_field(name="🔨  Action",     value="Roles stripped → **Banned**",         inline=True)
    if offender and offender.display_avatar:
        e.set_thumbnail(url=offender.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  AntiNuke v2", icon_url=CONFIG["SERVER_ICON"])

    try:
        if lc:
            await lc.send(embed=e)
    except Exception:
        pass

    # DM the guild owner
    try:
        if guild.owner:
            dm_e = discord.Embed(
                title="🚨  AntiNuke Alert — Your server was attacked!",
                description=f"**Server:** {guild.name}\n**Offender:** {name_str}\n**Reason:** {reason}\n\nThe attacker has been **banned** automatically.",
                color=0xFF0000,
                timestamp=datetime.utcnow(),
            )
            dm_e.set_footer(text="✦ TradeGG  ·  AntiNuke v2")
            await guild.owner.send(embed=dm_e)
    except Exception:
        pass


async def _an_punish(guild: discord.Guild, offender_id: int, reason: str, action: str = "unknown"):
    """Strip roles then ban. Debounced so a nuke wave only triggers once per user."""
    if offender_id in _an_punished:
        return
    if offender_id in ANTINUKE_WHITELIST:
        return
    # Never punish the bot itself or the guild owner
    if offender_id == guild.me.id:
        return
    if guild.owner and offender_id == guild.owner.id:
        return

    _an_punished.add(offender_id)

    member = guild.get_member(offender_id)
    try:
        if member:
            # Immediately revoke all dangerous permissions via role strip
            safe = [r for r in member.roles if r.is_default()]
            try:
                await member.edit(roles=safe, reason=f"[AntiNuke] {reason}")
            except Exception:
                pass
            # Timeout as extra measure while ban processes
            try:
                import datetime as _dt_inner
                until = _dt_inner.datetime.utcnow() + _dt_inner.timedelta(minutes=10)
                await member.timeout(until, reason="[AntiNuke] Nuker quarantine")
            except Exception:
                pass
        await guild.ban(
            discord.Object(id=offender_id),
            reason=f"[AntiNuke] {reason}"[:512],
            delete_message_days=0,
        )
    except discord.Forbidden:
        # Bot lacks perms — still alert
        pass
    except Exception as ex:
        print(f"[AntiNuke] Punish error for {offender_id}: {ex}")

    await _an_alert(guild, offender_id, reason, action)

    # Release debounce after 90s so re-ban works if they somehow rejoin
    await asyncio.sleep(90)
    _an_punished.discard(offender_id)


# ── Snapshot & Restore ────────────────────────────────────────────────────────

async def _an_snapshot_guild(guild: discord.Guild):
    """Take a full snapshot of channels, roles, and member role assignments."""
    channels = []
    for ch in guild.channels:
        try:
            channels.append({
                "name":        ch.name,
                "type":        str(ch.type),
                "position":    ch.position,
                "category_id": ch.category_id,
                "topic":       getattr(ch, 'topic', None),
            })
        except Exception:
            pass

    roles = []
    for r in guild.roles:
        if r.is_default():
            continue
        try:
            roles.append({
                "id":          r.id,
                "name":        r.name,
                "color":       r.color.value,
                "hoist":       r.hoist,
                "mentionable": r.mentionable,
                "position":    r.position,
                "permissions": r.permissions.value,
            })
        except Exception:
            pass

    # Snapshot every member's non-default role IDs
    members = {}
    for m in guild.members:
        try:
            role_ids = [r.id for r in m.roles if not r.is_default()]
            if role_ids:
                members[str(m.id)] = role_ids
        except Exception:
            pass

    _an_snapshot[guild.id] = {
        "channels":     channels,
        "roles":        roles,
        "members":      members,   # { member_id_str: [role_id, ...] }
        "snapped_at":   datetime.utcnow().isoformat(),
        "channel_count": len(channels),
        "role_count":    len(roles),
        "member_count":  len(members),
    }
    print(f"[AntiNuke] Snapshot taken for {guild.name}: {len(channels)} channels, {len(roles)} roles, {len(members)} members with roles.")


async def _an_restore_guild(guild: discord.Guild, requester: discord.Member) -> tuple[int, int, int]:
    """Restore deleted channels and roles from snapshot, then re-assign roles to members.
    Returns (ch_restored, role_restored, members_rerolled)."""
    snap = _an_snapshot.get(guild.id)
    if not snap:
        return 0, 0, 0

    existing_channel_names = {c.name.lower() for c in guild.channels}
    existing_role_names    = {r.name.lower() for r in guild.roles}

    ch_restored    = 0
    role_restored  = 0
    members_rolled = 0

    # ── Step 1: Restore roles (channels may depend on them) ──────────────────
    # Build old_id → new_role mapping so we can re-assign by original ID
    old_id_to_new_role: dict[int, discord.Role] = {}

    # First, map roles that still exist (weren't deleted)
    for snap_role in snap["roles"]:
        existing = discord.utils.get(guild.roles, name=snap_role["name"])
        if existing:
            old_id_to_new_role[snap_role["id"]] = existing

    # Recreate deleted roles
    for r in sorted(snap["roles"], key=lambda x: x["position"]):
        if r["name"].lower() not in existing_role_names:
            try:
                new_role = await guild.create_role(
                    name=r["name"],
                    color=discord.Color(r["color"]),
                    hoist=r["hoist"],
                    mentionable=r["mentionable"],
                    permissions=discord.Permissions(r["permissions"]),
                    reason=f"[AntiNuke] Restore by {requester}",
                )
                old_id_to_new_role[r["id"]] = new_role
                role_restored += 1
                await asyncio.sleep(0.5)
            except Exception as ex:
                print(f"[AntiNuke] Role restore error: {ex}")

    # ── Step 2: Restore channels ──────────────────────────────────────────────
    for ch in sorted(snap["channels"], key=lambda x: x["position"]):
        if ch["name"].lower() not in existing_channel_names:
            try:
                cat = guild.get_channel(ch["category_id"]) if ch["category_id"] else None
                ch_type = ch["type"]
                if "text" in ch_type:
                    await guild.create_text_channel(
                        name=ch["name"], category=cat,
                        topic=ch.get("topic"),
                        reason=f"[AntiNuke] Restore by {requester}",
                    )
                elif "voice" in ch_type:
                    await guild.create_voice_channel(
                        name=ch["name"], category=cat,
                        reason=f"[AntiNuke] Restore by {requester}",
                    )
                elif "category" in ch_type:
                    await guild.create_category(
                        name=ch["name"],
                        reason=f"[AntiNuke] Restore by {requester}",
                    )
                ch_restored += 1
                await asyncio.sleep(0.5)
            except Exception as ex:
                print(f"[AntiNuke] Channel restore error: {ex}")

    # ── Step 3: Re-assign roles to members ───────────────────────────────────
    member_snapshot = snap.get("members", {})
    for member_id_str, old_role_ids in member_snapshot.items():
        try:
            member = guild.get_member(int(member_id_str))
            if not member:
                continue
            current_role_ids = {r.id for r in member.roles}
            roles_to_add = []
            for old_rid in old_role_ids:
                new_role = old_id_to_new_role.get(old_rid)
                if new_role and new_role.id not in current_role_ids:
                    roles_to_add.append(new_role)
            if roles_to_add:
                await member.add_roles(*roles_to_add, reason=f"[AntiNuke] Role restore by {requester}")
                members_rolled += 1
                await asyncio.sleep(0.3)
        except Exception as ex:
            print(f"[AntiNuke] Member re-role error ({member_id_str}): {ex}")

    return ch_restored, role_restored, members_rolled


# ── on_ready: snapshot all guilds ─────────────────────────────────────────────

# ── Event listeners ───────────────────────────────────────────────────────────

@bot.event
async def on_guild_channel_delete(channel):
    actor = await _an_get_actor(channel.guild, discord.AuditLogAction.channel_delete)
    if actor and _an_record(actor, "channel_delete"):
        asyncio.create_task(_an_punish(channel.guild, actor,
            f"Mass channel deletion — deleted #{channel.name}", "channel_delete"))


@bot.event
async def on_guild_channel_create(channel):
    actor = await _an_get_actor(channel.guild, discord.AuditLogAction.channel_create)
    if actor and _an_record(actor, "channel_create"):
        asyncio.create_task(_an_punish(channel.guild, actor,
            f"Channel bomb — created #{channel.name}", "channel_create"))
        try:
            await channel.delete(reason="[AntiNuke] Channel bomb cleanup")
        except Exception:
            pass


@bot.event
async def on_guild_role_delete(role):
    actor = await _an_get_actor(role.guild, discord.AuditLogAction.role_delete)
    if actor and _an_record(actor, "role_delete"):
        asyncio.create_task(_an_punish(role.guild, actor,
            f"Mass role deletion — deleted @{role.name}", "role_delete"))


@bot.event
async def on_guild_role_create(role):
    actor = await _an_get_actor(role.guild, discord.AuditLogAction.role_create)
    if actor and _an_record(actor, "role_create"):
        asyncio.create_task(_an_punish(role.guild, actor,
            f"Role bomb — created @{role.name}", "role_create"))
        try:
            await role.delete(reason="[AntiNuke] Role bomb cleanup")
        except Exception:
            pass


@bot.event
async def on_member_ban(guild, user):
    actor = await _an_get_actor(guild, discord.AuditLogAction.ban, target_id=user.id)
    if actor and actor != guild.me.id and _an_record(actor, "ban"):
        asyncio.create_task(_an_punish(guild, actor,
            f"Mass ban — banned {user}", "ban"))


@bot.event
async def on_member_remove(member):
    guild = member.guild
    actor = await _an_get_actor(guild, discord.AuditLogAction.kick, target_id=member.id)
    if actor and actor != guild.me.id and _an_record(actor, "kick"):
        asyncio.create_task(_an_punish(guild, actor,
            f"Mass kick — kicked {member}", "kick"))


@bot.event
async def on_webhooks_update(channel):
    guild = channel.guild
    for audit_action, key, label in [
        (discord.AuditLogAction.webhook_create, "webhook_create", "webhook spam"),
        (discord.AuditLogAction.webhook_delete, "webhook_delete", "mass webhook deletion"),
    ]:
        actor = await _an_get_actor(guild, audit_action)
        if actor and _an_record(actor, key):
            asyncio.create_task(_an_punish(guild, actor,
                f"Mass {label} in #{channel.name}", key))


@bot.event
async def on_guild_emojis_update(guild, before, after):
    if len(after) < len(before):
        actor = await _an_get_actor(guild, discord.AuditLogAction.emoji_delete)
        if actor and _an_record(actor, "emoji_delete"):
            asyncio.create_task(_an_punish(guild, actor,
                f"Mass emoji deletion ({len(before)-len(after)} deleted)", "emoji_delete"))


@bot.event
async def on_guild_stickers_update(guild, before, after):
    if len(after) < len(before):
        actor = await _an_get_actor(guild, discord.AuditLogAction.sticker_delete)
        if actor and _an_record(actor, "sticker_delete"):
            asyncio.create_task(_an_punish(guild, actor,
                f"Mass sticker deletion ({len(before)-len(after)} deleted)", "sticker_delete"))


@bot.event
async def on_member_join(member):
    """Catch unauthorised admin bots being added."""
    if not member.bot:
        return
    guild = member.guild
    actor = await _an_get_actor(guild, discord.AuditLogAction.bot_add, target_id=member.id)
    if not actor or actor in ANTINUKE_WHITELIST:
        return
    await asyncio.sleep(2)   # wait for role assignment
    fresh = guild.get_member(member.id)
    if fresh and fresh.guild_permissions.administrator:
        asyncio.create_task(_an_punish(guild, actor,
            f"Added admin bot {member} ({member.id})", "bot_add_admin"))
        try:
            await guild.kick(member, reason="[AntiNuke] Unauthorised admin bot removed")
        except Exception:
            pass


@bot.event
async def on_guild_update(before, after):
    """Detect server rename, icon/banner wipe — flag if combined with other nuke activity."""
    actor = await _an_get_actor(after, discord.AuditLogAction.guild_update)
    if not actor or actor in ANTINUKE_WHITELIST:
        return
    changes = []
    if before.name != after.name:
        changes.append(f"name changed to `{after.name}`")
    if before.icon != after.icon and after.icon is None:
        changes.append("icon wiped")
    if hasattr(before, 'banner') and before.banner != after.banner and getattr(after, 'banner', None) is None:
        changes.append("banner wiped")
    if changes:
        recent_nukes = sum(
            len(_an_action_log[actor].get(k, deque()))
            for k in ("channel_delete", "role_delete", "ban", "kick")
        )
        if recent_nukes >= 1:
            asyncio.create_task(_an_punish(after, actor,
                "Server update during nuke attack: " + ", ".join(changes), "guild_update"))


@bot.event
async def on_guild_role_update(before, after):
    """Detect role being silently granted administrator."""
    if after.permissions.administrator and not before.permissions.administrator:
        actor = await _an_get_actor(after.guild, discord.AuditLogAction.role_update)
        if actor and actor not in ANTINUKE_WHITELIST and actor != after.guild.me.id:
            asyncio.create_task(_an_punish(after.guild, actor,
                f"Granted Administrator permission to role @{after.name}", "role_perm_admin"))


@bot.event
async def on_guild_channel_update(before, after):
    """Detect mass permission lockout — someone removing @everyone view_channel."""
    if not hasattr(after, 'overwrites'):
        return
    actor = await _an_get_actor(after.guild, discord.AuditLogAction.overwrite_update)
    if actor and _an_record(actor, "channel_perms"):
        asyncio.create_task(_an_punish(after.guild, actor,
            f"Mass channel permission override on #{after.name}", "channel_perms"))





@bot.event
async def on_thread_create(thread):
    actor = await _an_get_actor(thread.guild, discord.AuditLogAction.thread_create)
    if actor and _an_record(actor, "thread_create"):
        asyncio.create_task(_an_punish(thread.guild, actor,
            f"Thread bomb — created #{thread.name}", "thread_create"))
        try:
            await thread.delete(reason="[AntiNuke] Thread bomb cleanup")
        except Exception:
            pass



@bot.event
async def on_member_update(before, after):
    """Catch mass timeout (mute-nuke)."""
    if after.timed_out_until and not before.timed_out_until:
        actor = await _an_get_actor(after.guild, discord.AuditLogAction.member_update, target_id=after.id)
        if actor and actor != after.guild.me.id and _an_record(actor, "member_timeout"):
            asyncio.create_task(_an_punish(after.guild, actor,
                f"Mass timeout (mute-nuke) — timed out {after}", "member_timeout"))


# ── Admin commands ─────────────────────────────────────────────────────────────

@bot.command(name="antinuke")
@commands.has_permissions(administrator=True)
async def antinuke_cmd(ctx, action: str = "status", sub: str = None):
    """AntiNuke control panel. Usage: .antinuke <on|off|status|whitelist|threshold|restore|logs>"""
    global ANTINUKE_ENABLED
    try:
        await ctx.message.delete()
    except Exception:
        pass
    action = action.lower()

    # ── on / off ──────────────────────────────────────────────────────────────
    if action == "on":
        ANTINUKE_ENABLED = True
        e = discord.Embed(title="🛡️  AntiNuke ✦ Enabled",
                          description="AntiNuke v2 is now **fully active** and monitoring all events.",
                          color=0x57F287, timestamp=datetime.utcnow())

    elif action == "of":
        ANTINUKE_ENABLED = False
        e = discord.Embed(title="⚠️  AntiNuke ✦ Disabled",
                          description="⚠️ AntiNuke is **off**. Your server is **unprotected**!",
                          color=0xED4245, timestamp=datetime.utcnow())

    # ── whitelist ─────────────────────────────────────────────────────────────
    elif action == "whitelist":
        if not sub or not ctx.message.mentions:
            await ctx.send("❌ Usage: `$antinuke whitelist <add|remove> @user`", delete_after=8)
            return
        uid = ctx.message.mentions[0].id
        if sub.lower() == "add":
            ANTINUKE_WHITELIST.add(uid)
            e = discord.Embed(title="🛡️  Whitelist — Added",
                              description=f"<@{uid}> is now **whitelisted** and will never be punished.",
                              color=0x57F287, timestamp=datetime.utcnow())
        else:
            ANTINUKE_WHITELIST.discard(uid)
            e = discord.Embed(title="🛡️  Whitelist — Removed",
                              description=f"<@{uid}> has been **removed** from the whitelist.",
                              color=0xED4245, timestamp=datetime.utcnow())

    # ── threshold ─────────────────────────────────────────────────────────────
    elif action == "threshold":
        args = ctx.message.content.split()
        # .antinuke threshold <action> <count> <seconds>
        if len(args) < 5:
            lines = "\n".join(f"`{k}` — **{v[0]}** per **{v[1]}s**" for k, v in ANTINUKE_THRESHOLDS.items())
            e = discord.Embed(title="🛡️  AntiNuke ✦ Thresholds", description=lines,
                              color=0x5865F2, timestamp=datetime.utcnow())
            e.set_footer(text="Usage: .antinuke threshold <action> <count> <seconds>")
        else:
            key, count, secs = args[2], args[3], args[4]
            if key not in ANTINUKE_THRESHOLDS:
                await ctx.send(f"❌ Unknown action `{key}`. Valid: {', '.join(ANTINUKE_THRESHOLDS)}", delete_after=10)
                return
            ANTINUKE_THRESHOLDS[key] = (int(count), int(secs))
            e = discord.Embed(title="🛡️  Threshold Updated",
                              description=f"`{key}` → **{count}** actions per **{secs}s**",
                              color=0x57F287, timestamp=datetime.utcnow())

    # ── restore ───────────────────────────────────────────────────────────────
    elif action == "restore":
        snap = _an_snapshot.get(ctx.guild.id)
        if not snap:
            await ctx.send("❌ No snapshot available for this server. Restart the bot to take one.", delete_after=10)
            return
        member_count = len(snap.get("members", {}))
        msg = await ctx.send(f"🔄 Restoring channels, roles, and re-assigning roles to **{member_count}** member(s)... This may take a while.")
        ch_r, role_r, mem_r = await _an_restore_guild(ctx.guild, ctx.author)
        # Re-snapshot after restore
        await _an_snapshot_guild(ctx.guild)
        e = discord.Embed(
            title="🛡️  Restore ✦ Complete",
            description=(
                f"✅  **{ch_r}** channel(s) restored\n"
                f"✅  **{role_r}** role(s) recreated\n"
                f"✅  **{mem_r}** member(s) re-assigned their roles\n\n"
                "Snapshot has been refreshed."
            ),
            color=0x57F287, timestamp=datetime.utcnow(),
        )
        try:
            await msg.delete()
        except Exception:
            pass

    # ── logs ──────────────────────────────────────────────────────────────────
    elif action == "logs":
        if not _an_trigger_log:
            e = discord.Embed(title="🛡️  AntiNuke Logs",
                              description="No triggers recorded yet — server is clean ✅",
                              color=0x57F287, timestamp=datetime.utcnow())
        else:
            lines = []
            for ts, uid, act, detail in reversed(_an_trigger_log[-15:]):
                dt = datetime.utcfromtimestamp(ts).strftime("%m/%d %H:%M:%S")
                lines.append(f"`{dt}` <@{uid}> — `{act}` — {detail}")
            e = discord.Embed(title=f"🛡️  AntiNuke Logs — Last {min(15, len(_an_trigger_log))} Triggers",
                              description="\n".join(lines),
                              color=0xED4245, timestamp=datetime.utcnow())

    # ── snapshot ──────────────────────────────────────────────────────────────
    elif action == "snapshot":
        msg = await ctx.send("📸 Taking fresh snapshot...")
        await _an_snapshot_guild(ctx.guild)
        snap = _an_snapshot[ctx.guild.id]
        try:
            await msg.delete()
        except Exception:
            pass
        e = discord.Embed(title="📸  Snapshot ✦ Taken",
                          description=f"Captured **{snap['channel_count']}** channels, **{snap['role_count']}** roles, and **{snap.get('member_count', 0)}** members' role assignments.",
                          color=0x57F287, timestamp=datetime.utcnow())

    # ── status (default) ──────────────────────────────────────────────────────
    else:
        wl = ", ".join(f"<@{u}>" for u in ANTINUKE_WHITELIST) or "`None`"
        snap = _an_snapshot.get(ctx.guild.id, {})
        snapped = snap.get("snapped_at", "Never")[:19] if snap else "Never"
        thresh_lines = "\n".join(f"`{k}` — **{v[0]}** per **{v[1]}s**" for k, v in ANTINUKE_THRESHOLDS.items())
        e = discord.Embed(
            title="🛡️  AntiNuke ✦ Status Dashboard",
            color=0x57F287 if ANTINUKE_ENABLED else 0xED4245,
            timestamp=datetime.utcnow(),
        )
        e.add_field(name="🔒  Status",      value="✅ **Active**" if ANTINUKE_ENABLED else "❌ **Disabled**", inline=True)
        e.add_field(name="🚨  Triggers",    value=f"`{len(_an_trigger_log)}` total",  inline=True)
        e.add_field(name="📸  Snapshot",    value=f"`{snapped} UTC`",                 inline=True)
        e.add_field(name="🤍  Whitelist",   value=wl,                                 inline=False)
        e.add_field(name="📊  Thresholds",  value=thresh_lines,                       inline=False)
        e.add_field(name="📌  Commands",
                    value="`$antinuke on/off` `$antinuke whitelist add/remove @user`\n"
                          "`$antinuke threshold <action> <count> <secs>` `$antinuke restore`\n"
                          "`$antinuke logs` `$antinuke snapshot`",
                    inline=False)

    e.set_footer(text="✦ TradeGG  ·  AntiNuke v2", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e, delete_after=60)


@antinuke_cmd.error
async def antinuke_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ Administrator only.", delete_after=5)


# ─── PURGE ─────────────────────────────────────────────────────────────────────

@bot.command(name="purge")
@commands.has_permissions(manage_messages=True)
async def purge(ctx, amount: int = None):
    """Delete messages. Usage: .purge <amount>"""
    try:
        await ctx.message.delete()
    except Exception:
        pass
    if amount is None:
        await ctx.send("❌ Usage: `$purge <amount>`", delete_after=5)
        return
    if amount < 1 or amount > 500:
        await ctx.send("❌ Amount must be between 1 and 500.", delete_after=5)
        return
    deleted = await ctx.channel.purge(limit=amount)
    e = discord.Embed(
        description=f"🗑️  Deleted **{len(deleted)}** message(s).",
        color=0xED4245,
        timestamp=datetime.utcnow(),
    )
    e.set_footer(text=f"Purged by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
    msg = await ctx.send(embed=e)
    await msg.delete(delay=4)

@purge.error
async def purge_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ You need **Manage Messages** to use this.", delete_after=5)
    elif isinstance(error, commands.BadArgument):
        await ctx.send("❌ Please provide a valid number. Usage: `$purge <amount>`", delete_after=5)


# ─── DIH ───────────────────────────────────────────────────────────────────────

@bot.command(name="dih")
async def dih(ctx, target: discord.Member = None):
    """Check dih size. Usage: .dih [@user]"""
    import random
    target = target or ctx.author
    size = random.randint(1, 20)
    bar = "█" * size + "░" * (20 - size)
    if size <= 5:
        comment = "ggs bro ggs 💀"
    elif size <= 9:
        comment = "not bad kid not bad 😐"
    elif size <= 15:
        comment = "oohlala ts kinda big 👀"
    else:
        comment = "DAMN TS NGA PACKIN YO 🍆💥"
    e = discord.Embed(
        title="🍆  TradeGG Dih Measurer™",
        description=f"**{target.display_name}'s dih:**\n`{bar}` **{size} inches**\n\n{comment}",
        color=0x9B59B6,
        timestamp=datetime.utcnow(),
    )
    e.set_thumbnail(url=target.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  Very Scientific", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)


# ─── DELETEWARN ───────────────────────────────────────────────────────────────

@bot.command(name="deletewarn", aliases=["delwarn", "removewarn"])
async def delete_warn(ctx, target: discord.Member = None, warn_num: int = None):
    """Delete a specific warning by number. Usage: .deletewarn @user <warn#>"""
    try:
        await ctx.message.delete()
    except:
        pass

    if not can_warn(ctx.author):
        await ctx.send("❌ You do not have permission to use this command.", delete_after=8)
        return

    if target is None or warn_num is None:
        await ctx.send("❌ Usage: `$deletewarn @user <warn number>`\nRun `$warnings @user` to see warn numbers.", delete_after=10)
        return

    user_warns = warn_data.get(target.id, [])
    if not user_warns:
        await ctx.send(f"❌ {target.mention} has no warnings.", delete_after=8)
        return

    if warn_num < 1 or warn_num > len(user_warns):
        await ctx.send(f"❌ Invalid warn number. {target.mention} has **{len(user_warns)}** warning(s). Use `$warnings @user` to see them.", delete_after=10)
        return

    removed = user_warns.pop(warn_num - 1)
    warn_data[target.id] = user_warns
    save_warn_data(warn_data)

    e = discord.Embed(
        title=f"{EMOJI_WARN}  Warning Removed",
        color=0x57F287,
        timestamp=datetime.utcnow(),
    )
    e.set_author(name=f"Removed by {ctx.author.display_name}", icon_url=ctx.author.display_avatar.url)
    e.add_field(name="👤  User",          value=target.mention,                       inline=True)
    e.add_field(name="📊  Remaining",     value=f"`{len(user_warns)}` warning(s)",    inline=True)
    e.add_field(name="📝  Removed Warn",  value=removed.get("reason", "No reason"),   inline=False)
    e.add_field(name="🛡️  Originally By", value=removed.get("by_name", "Unknown"),    inline=True)
    e.set_thumbnail(url=target.display_avatar.url)
    e.set_footer(text="✦ TradeGG  ·  Warn System", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)

@delete_warn.error
async def delete_warn_error(ctx, error):
    if isinstance(error, commands.MemberNotFound):
        await ctx.send("❌ User not found.", delete_after=8)
    elif isinstance(error, commands.BadArgument):
        await ctx.send("❌ Usage: `$deletewarn @user <warn number>` — warn number must be a whole number.", delete_after=8)
    else:
        await ctx.send(f"❌ Error: {error}", delete_after=8)


# ─── MMFEE ────────────────────────────────────────────────────────────────────

class MMFeeView(discord.ui.View):
    def __init__(self, invoker: discord.Member, trader1: discord.Member, trader2: discord.Member):
        super().__init__(timeout=120)
        self.invoker = invoker
        self.trader1 = trader1
        self.trader2 = trader2

    def _check(self, interaction: discord.Interaction) -> bool:
        if interaction.user != self.invoker:
            return False
        return True

    async def _resolve(self, interaction: discord.Interaction, payer: str):
        if payer == "trader1":
            payer_mention = self.trader1.mention
            desc = f"{self.trader1.mention} will pay the **full middleman fee**."
        elif payer == "trader2":
            payer_mention = self.trader2.mention
            desc = f"{self.trader2.mention} will pay the **full middleman fee**."
        else:
            desc = f"{self.trader1.mention} and {self.trader2.mention} will **each pay 50%** of the middleman fee."

        e = discord.Embed(
            title="💸  MM Fee ✦ Agreed",
            description=desc,
            color=0x57F287,
            timestamp=datetime.utcnow(),
        )
        e.add_field(name="👤  Trader 1", value=self.trader1.mention, inline=True)
        e.add_field(name="👤  Trader 2", value=self.trader2.mention, inline=True)
        e.set_footer(text="✦ TradeGG  ·  Middleman Fee", icon_url=CONFIG["SERVER_ICON"])
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(embed=e, view=self)

    @discord.ui.button(label="Trader 1 Pays", style=discord.ButtonStyle.blurple, emoji="1️⃣", row=0)
    async def trader1_pays(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._check(interaction):
            await interaction.response.send_message("❌ Only the middleman can select this.", ephemeral=True); return
        await self._resolve(interaction, "trader1")

    @discord.ui.button(label="Trader 2 Pays", style=discord.ButtonStyle.blurple, emoji="2️⃣", row=0)
    async def trader2_pays(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._check(interaction):
            await interaction.response.send_message("❌ Only the middleman can select this.", ephemeral=True); return
        await self._resolve(interaction, "trader2")

    @discord.ui.button(label="50/50 Split", style=discord.ButtonStyle.green, emoji="⚖️", row=0)
    async def split(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._check(interaction):
            await interaction.response.send_message("❌ Only the middleman can select this.", ephemeral=True); return
        await self._resolve(interaction, "split")

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


@bot.command(name="mmfee")
async def mmfee(ctx, trader1: discord.Member = None, trader2: discord.Member = None):
    """Set who pays the middleman fee. Usage: .mmfee @trader1 @trader2"""
    try:
        await ctx.message.delete()
    except:
        pass

    if trader1 is None or trader2 is None:
        await ctx.send("❌ Usage: `$mmfee @trader1 @trader2`", delete_after=8)
        return

    if trader1 == trader2:
        await ctx.send("❌ Trader 1 and Trader 2 must be different users.", delete_after=8)
        return

    e = discord.Embed(
        title="💸  Middleman Fee",
        description=(
            "Middlemen dedicate their time to safely facilitating your trade — verifying both sides, "
            "holding assets, and ensuring neither party gets scammed. The fee is a small compensation "
            "for that service and the trust you place in us.\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            f"👤  **Trader 1:** {trader1.mention}\n"
            f"👤  **Trader 2:** {trader2.mention}\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n\n"
            "**Who is covering the middleman fee?**"
        ),
        color=0x5865F2,
        timestamp=datetime.utcnow(),
    )
    e.set_thumbnail(url=CONFIG["SERVER_ICON"])
    e.set_footer(text="✦ TradeGG  ·  Middleman Fee", icon_url=CONFIG["SERVER_ICON"])
    view = MMFeeView(invoker=ctx.author, trader1=trader1, trader2=trader2)
    await ctx.send(embed=e, view=view)

@mmfee.error
async def mmfee_error(ctx, error):
    if isinstance(error, commands.MemberNotFound):
        await ctx.send("❌ One or both users not found. Make sure to @mention them.", delete_after=8)
    else:
        await ctx.send(f"❌ Usage: `$mmfee @trader1 @trader2`", delete_after=8)


# ─── CONFIRM TRADE ────────────────────────────────────────────────────────────

class ConfirmTradeView(discord.ui.View):
    def __init__(self, trader1: discord.Member, trader2: discord.Member, middleman: discord.Member, trade_desc: str):
        super().__init__(timeout=300)
        self.trader1    = trader1
        self.trader2    = trader2
        self.middleman  = middleman
        self.trade_desc = trade_desc
        self.confirmed  = set()   # user IDs who confirmed
        self.denied     = False

    async def _update(self, interaction: discord.Interaction):
        t1_status = "✅" if self.trader1.id in self.confirmed else "⏳"
        t2_status = "✅" if self.trader2.id in self.confirmed else "⏳"

        e = discord.Embed(
            title="🤝  Trade Confirmation ✦ TradeGG",
            description=(
                f"**Trade:** {self.trade_desc}\n\n"
                f"{t1_status}  {self.trader1.mention}\n"
                f"{t2_status}  {self.trader2.mention}\n\n"
                "*Both traders must confirm to proceed.*"
            ),
            color=0xF1C40F if len(self.confirmed) < 2 else 0x57F287,
            timestamp=datetime.utcnow(),
        )
        e.set_footer(text="✦ TradeGG  ·  Trade Confirmation — expires in 5 min", icon_url=CONFIG["SERVER_ICON"])

        if len(self.confirmed) == 2:
            e.title = "✅  Trade Confirmed!"
            e.description = (
                f"**Trade:** {self.trade_desc}\n\n"
                f"✅  {self.trader1.mention}\n"
                f"✅  {self.trader2.mention}\n\n"
                f"Both traders have confirmed. **{self.middleman.mention}** may proceed."
            )
            e.color = 0x57F287
            for item in self.children:
                item.disabled = True
            await interaction.response.edit_message(embed=e, view=self)
        else:
            await interaction.response.edit_message(embed=e, view=self)

    @discord.ui.button(label="✅ Confirm Trade", style=discord.ButtonStyle.green, row=0)
    async def confirm_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in (self.trader1.id, self.trader2.id):
            await interaction.response.send_message("❌ Only the two traders can confirm this trade.", ephemeral=True); return
        if interaction.user.id in self.confirmed:
            await interaction.response.send_message("✅ You already confirmed.", ephemeral=True); return
        self.confirmed.add(interaction.user.id)
        await self._update(interaction)

    @discord.ui.button(label="❌ Deny Trade", style=discord.ButtonStyle.red, row=0)
    async def deny_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in (self.trader1.id, self.trader2.id):
            await interaction.response.send_message("❌ Only the two traders can deny this trade.", ephemeral=True); return
        self.denied = True
        e = discord.Embed(
            title="❌  Trade Denied ✦ Cancelled",
            description=(
                f"{interaction.user.mention} has **denied** the trade.\n\n"
                f"**Trade:** {self.trade_desc}\n\n"
                f"The trade has been cancelled. Please contact your middleman."
            ),
            color=0xED4245,
            timestamp=datetime.utcnow(),
        )
        e.set_footer(text="✦ TradeGG  ·  Trade Confirmation", icon_url=CONFIG["SERVER_ICON"])
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(embed=e, view=self)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


@bot.command(name="confirmtrade", aliases=["ctrade", "tradconfirm", "confirm"])
async def confirm_trade(ctx, trader1: discord.Member = None, trader2: discord.Member = None, *, trade_desc: str = "No description provided"):
    """Send a trade confirmation request to both traders. Usage: .confirm @trader1 @trader2 <description>"""
    try:
        await ctx.message.delete()
    except:
        pass

    if trader1 is None or trader2 is None:
        await ctx.send("❌ Usage: `$confirm @trader1 @trader2 <trade description>`", delete_after=8)
        return

    if trader1 == trader2:
        await ctx.send("❌ Both traders must be different users.", delete_after=8)
        return

    e = discord.Embed(
        title="🤝  Trade Confirmation ✦ Required",
        description=(
            f"**Trade Details:** {trade_desc}\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            f"⏳  {trader1.mention}\n"
            f"⏳  {trader2.mention}\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n\n"
            "Both traders must confirm below before the middleman proceeds. "
            "If either party denies, the trade will be cancelled immediately."
        ),
        color=0xF1C40F,
        timestamp=datetime.utcnow(),
    )
    e.add_field(name="🛡️  Middleman", value=ctx.author.mention, inline=True)
    e.add_field(name="⏱️  Expires", value="5 minutes", inline=True)
    e.set_thumbnail(url=CONFIG["SERVER_ICON"])
    e.set_footer(text="✦ TradeGG  ·  Trade Confirmation", icon_url=CONFIG["SERVER_ICON"])

    view = ConfirmTradeView(trader1=trader1, trader2=trader2, middleman=ctx.author, trade_desc=trade_desc)
    await ctx.send(content=f"{trader1.mention} {trader2.mention}", embed=e, view=view)

@confirm_trade.error
async def confirm_trade_error(ctx, error):
    if isinstance(error, commands.MemberNotFound):
        await ctx.send("❌ One or both users not found. Make sure to @mention them.", delete_after=8)
    else:
        await ctx.send(f"❌ Usage: `$confirm @trader1 @trader2 <description>`", delete_after=8)


# ─── MM INFO ─────────────────────────────────────────────────────────────────

@bot.command(name="mminfo")
async def mminfo(ctx):
    """Explains how the middleman process works."""
    try:
        await ctx.message.delete()
    except:
        pass

    e = discord.Embed(
        title="🛡️  How Middlemanning Works ✦ TradeGG",
        description=(
            "A middleman is a **trusted, neutral third party** who steps in between two traders "
            "to make sure the exchange is 100% safe for both sides. Here's exactly what happens:\n\u200b"
        ),
        color=0x5865F2,
        timestamp=datetime.utcnow(),
    )

    e.add_field(
        name="╔══════════════════════╗\n📦  Step 1 — Trader 1 Sends Their Item",
        value=(
            "Trader 1 hands over their item/payment to the middleman first. "
            "Nothing moves forward until this is received and verified.\n\u200b"
        ),
        inline=False,
    )
    e.add_field(
        name="▸  Step 2 — Trader 2 Sends Their Item",
        value=(
            "Once the middleman has confirmed Trader 1's item, Trader 2 sends theirs. "
            "Both items are now safely held by the middleman.\n\u200b"
        ),
        inline=False,
    )
    e.add_field(
        name="▸  Step 3 — The Exchange",
        value=(
            "The middleman delivers Trader 1's item to Trader 2, and Trader 2's item to Trader 1. "
            "Both parties receive what was agreed — simultaneously and securely.\n\u200b"
        ),
        inline=False,
    )
    e.add_field(
        name="▸  Step 4 — Trade Complete",
        value=(
            "Both traders confirm receipt. The middleman logs the completed trade. "
            "You're done — safely and scam-free.\n\u200b"
        ),
        inline=False,
    )
    e.add_field(
        name="🔒  Why Use a Middleman?",
        value=(
            "• Neither trader ever has to trust the other directly\n"
            "• The middleman **never** releases an item until both sides have delivered\n"
            "• All trades are logged and transcribed\n"
            "• Our middlemen are verified, trained, and held accountable"
        ),
        inline=False,
    )

    e.set_thumbnail(url=CONFIG["SERVER_ICON"])
    e.set_image(url=CONFIG["SERVER_BANNER"])
    e.set_footer(text="✦ TradeGG  ·  Safe. Trusted. Professional.", icon_url=CONFIG["SERVER_ICON"])

    await ctx.send(embed=e)


# ─── ROLE BACKUP STORAGE ──────────────────────────────────────────────────────
# Maps user_id -> list of role IDs saved before demotion
_role_backup: dict[int, list[int]] = {}

# All role config keys set up via $start — any role the member holds that matches
# one of these will be stripped on $demote and restored on $restore.
_START_ROLE_KEYS = [
    "MIDDLEMAN_ROLE_ID",
    "LEAD_COORD_ROLE_ID",
    "TRUSTED_TRADER_ROLE_ID",
    "SUPREME_ROLE_ID",
    "BAN_PERMS_ROLE_ID",
    "VERIFIED_ROLE_ID",
    "HITTER_ROLE_ID",
    "SMALL_TRADE_PING_ROLE_ID",
    "BIG_TRADE_PING_ROLE_ID",
    "MASSIVE_TRADE_PING_ROLE_ID",
    "SUPPORT_PING_ROLE_ID",
    "INDEX_PING_ROLE_ID",
]

def _get_all_configured_role_ids(guild_id: int) -> set[int]:
    """Return the set of all role IDs that have been configured via $start for this guild,
    plus any roles defined in ROLE_IDS (Phase 2 of $start)."""
    ids = set()
    # Phase 1 fixed role keys
    for key in _START_ROLE_KEYS:
        rid = get_config(guild_id, key)
        if rid:
            ids.add(rid)
    # Phase 2 named roles (ROLE_IDS dict)
    role_ids_map = guild_configs.get(guild_id, {}).get("ROLE_IDS", {})
    ids.update(role_ids_map.values())
    return ids


# ─── DEMOTE ───────────────────────────────────────────────────────────────────

@bot.command(name="demote")
async def demote_to_hitter(ctx, target: discord.Member = None):
    """Temporarily strip all $start-configured roles down to Hitter/Verified.
    Any member can run $demote on themselves. Only admins can target others.
    Usage: $demote          — demote yourself
           $demote @user    — demote someone else (admin only)"""
    try:
        await ctx.message.delete()
    except Exception:
        pass

    # Resolve target — default to self
    if target is None:
        target = ctx.author
    elif target != ctx.author and not ctx.author.guild_permissions.administrator:
        await ctx.send("❌ Only admins can demote other members.", delete_after=8)
        return

    if target.guild_permissions.administrator:
        await ctx.send("❌ Cannot demote an administrator.", delete_after=8)
        return

    # Determine the role to land on: prefer HITTER_ROLE_ID, fall back to VERIFIED_ROLE_ID
    hitter_rid   = get_config(ctx.guild.id, "HITTER_ROLE_ID")
    verified_rid = get_config(ctx.guild.id, "VERIFIED_ROLE_ID")
    demote_role  = (ctx.guild.get_role(hitter_rid) if hitter_rid else None) \
                or (ctx.guild.get_role(verified_rid) if verified_rid else None)

    if not demote_role:
        await ctx.send(
            "❌ Neither a Hitter nor Verified role is configured. Ask an admin to run `$start`.",
            delete_after=8,
        )
        return

    # Collect all roles the member holds that were configured via $start
    configured_ids = _get_all_configured_role_ids(ctx.guild.id)
    # Don't save or strip the landing role itself
    configured_ids.discard(demote_role.id)

    roles_to_strip = [r for r in target.roles if r.id in configured_ids]

    if not roles_to_strip:
        await ctx.send(
            f"❌ {'You have' if target == ctx.author else f'{target.display_name} has'} "
            f"no configured roles to demote from.",
            delete_after=8,
        )
        return

    _role_backup[target.id] = [r.id for r in roles_to_strip]

    try:
        await target.remove_roles(*roles_to_strip, reason=f"[Demote] by {ctx.author}")
        if demote_role not in target.roles:
            await target.add_roles(demote_role, reason=f"[Demote] by {ctx.author}")
    except discord.Forbidden:
        await ctx.send("❌ I don't have permission to modify that member's roles.", delete_after=8)
        return

    self_action  = target == ctx.author
    stripped_names = ", ".join(f"`{r.name}`" for r in roles_to_strip)
    restore_hint   = "`$restore`" if self_action else f"`$restore {target.mention}`"

    e = discord.Embed(
        title="⬇️  Temporary Demotion ✦ TradeGG",
        description=(
            f"{"Your" if self_action else f"{target.mention}\u2019s"} configured roles have been stripped "
            f"— {'you are' if self_action else 'they are'} now at {demote_role.mention}.\n\n"
            f"Run {restore_hint} to reinstate them."
        ),
        color=0xED4245,
        timestamp=datetime.utcnow(),
    )
    e.set_author(
        name="Self-demote" if self_action else f"Demoted by {ctx.author.display_name}",
        icon_url=ctx.author.display_avatar.url,
    )
    e.set_thumbnail(url=target.display_avatar.url)
    e.add_field(name="💾  Roles Saved", value=stripped_names, inline=False)
    e.set_footer(text="✦ TradeGG  ·  Temporary Demotion", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)

    if not self_action:
        log_ch = bot.get_channel(CONFIG["STAFF_CHAT_ID"])
        if log_ch:
            le = discord.Embed(title="⬇️  Demotion Log ✦ TradeGG", color=0xED4245, timestamp=datetime.utcnow())
            le.add_field(name="👤  Member",      value=target.mention,       inline=True)
            le.add_field(name="🛡️  By",          value=ctx.author.mention,   inline=True)
            le.add_field(name="📌  Now Has",      value=demote_role.mention,  inline=True)
            le.add_field(name="💾  Roles Saved",  value=stripped_names,       inline=False)
            le.set_footer(text="✦ TradeGG  ·  Use $restore to reinstate", icon_url=CONFIG["SERVER_ICON"])
            await log_ch.send(embed=le)


@demote_to_hitter.error
async def demote_error(ctx, error):
    if isinstance(error, commands.MemberNotFound):
        await ctx.send("❌ Member not found. Make sure to @mention them.", delete_after=8)
    else:
        await ctx.send("❌ Usage: `$demote` (yourself) or `$demote @user` (admin only)", delete_after=8)


# ─── RESTORE ──────────────────────────────────────────────────────────────────

@bot.command(name="restore")
async def restore_roles(ctx, target: discord.Member = None):
    """Restore roles saved by $demote.
    Any member can restore themselves. Only admins can target others.
    Usage: $restore         — restore yourself
           $restore @user   — restore someone else (admin only)"""
    try:
        await ctx.message.delete()
    except Exception:
        pass

    if target is None:
        target = ctx.author
    elif target != ctx.author and not ctx.author.guild_permissions.administrator:
        await ctx.send("❌ Only admins can restore other members.", delete_after=8)
        return

    saved_ids = _role_backup.get(target.id)
    if not saved_ids:
        msg = "You don't" if target == ctx.author else f"{target.display_name} doesn't"
        await ctx.send(f"❌ {msg} have any saved roles. Use `$demote` first.", delete_after=10)
        return

    # Determine the demote landing role to remove after restore
    hitter_rid   = get_config(ctx.guild.id, "HITTER_ROLE_ID")
    verified_rid = get_config(ctx.guild.id, "VERIFIED_ROLE_ID")
    demote_role  = (ctx.guild.get_role(hitter_rid) if hitter_rid else None) \
                or (ctx.guild.get_role(verified_rid) if verified_rid else None)

    roles_to_restore = [ctx.guild.get_role(r) for r in saved_ids if ctx.guild.get_role(r)]

    if not roles_to_restore:
        await ctx.send("❌ The saved roles no longer exist in this server.", delete_after=8)
        _role_backup.pop(target.id, None)
        return

    try:
        await target.add_roles(*roles_to_restore, reason=f"[Restore] by {ctx.author}")
        # Remove the demote-landing role if it wasn't originally one of their roles
        if demote_role and demote_role.id not in saved_ids and demote_role in target.roles:
            await target.remove_roles(demote_role, reason=f"[Restore] by {ctx.author}")
    except discord.Forbidden:
        await ctx.send("❌ I don't have permission to modify that member's roles.", delete_after=8)
        return

    _role_backup.pop(target.id, None)

    self_action    = target == ctx.author
    restored_names = ", ".join(f"`{r.name}`" for r in roles_to_restore)

    e = discord.Embed(
        title="⬆️  Roles Restored ✦ TradeGG",
        description=("Your" if self_action else f"{target.mention}’s") + " roles have been fully reinstated.",
        color=0x57F287,
        timestamp=datetime.utcnow(),
    )
    e.set_author(
        name="Self-restore" if self_action else f"Restored by {ctx.author.display_name}",
        icon_url=ctx.author.display_avatar.url,
    )
    e.set_thumbnail(url=target.display_avatar.url)
    e.add_field(name="✅  Roles Reinstated", value=restored_names, inline=False)
    e.set_footer(text="✦ TradeGG  ·  Role Restoration", icon_url=CONFIG["SERVER_ICON"])
    await ctx.send(embed=e)

    if not self_action:
        log_ch = bot.get_channel(CONFIG["STAFF_CHAT_ID"])
        if log_ch:
            le = discord.Embed(title="⬆️  Restore Log ✦ TradeGG", color=0x57F287, timestamp=datetime.utcnow())
            le.add_field(name="👤  Member",     value=target.mention,     inline=True)
            le.add_field(name="🛡️  By",         value=ctx.author.mention, inline=True)
            le.add_field(name="✅  Roles Given", value=restored_names,     inline=False)
            le.set_footer(text="✦ TradeGG  ·  Role Restoration", icon_url=CONFIG["SERVER_ICON"])
            await log_ch.send(embed=le)


@restore_roles.error
async def restore_error(ctx, error):
    if isinstance(error, commands.MemberNotFound):
        await ctx.send("❌ Member not found. Make sure to @mention them.", delete_after=8)
    else:
        await ctx.send("❌ Usage: `$restore` (yourself) or `$restore @user` (admin only)", delete_after=8)


if __name__ == "__main__":
    bot.run('MTQ4NjcxMjkwNzI5NDE3OTMyOA.GW9o4q.3TcooNXcOXoc6HcL1qzMP3QbQLSni0tN4bdijc')
