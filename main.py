import discord
from discord.ext import commands, tasks
from discord import app_commands
from quart import Quart, render_template, request, redirect, session
import aiohttp
import json
import os
import io
import time
import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw

# =====================================================================
# 1. ENVIRONMENT CONFIG (Render.com Ready)
# =====================================================================
BOT_TOKEN = os.getenv("BOT_TOKEN", "APNA_BOT_TOKEN_YAHAN_DAALEIN")
CLIENT_ID = os.getenv("CLIENT_ID", "APNA_CLIENT_ID_YAHAN_DAALEIN")
CLIENT_SECRET = os.getenv("CLIENT_SECRET", "APNA_CLIENT_SECRET_YAHAN_DAALEIN")
REDIRECT_URI = os.getenv("REDIRECT_URI", "http://127.0.0")
SECRET_KEY = os.getenv("SECRET_KEY", "koya_audited_master_key_2026")
PORT = int(os.getenv("PORT", 5000))

# =====================================================================
# 2. COMPLETE DATABASE ENGINE
# =====================================================================
DB_FILE = "database.json"

DEFAULT_CFG = {
    "prefix": "!",
    "language": "hinglish",
    "timezone": "Asia/Kolkata",
    "join_enabled": False,
    "join_channel": "none",
    "join_msg": "Swagat hai {user} hamare server **{server}** mein! 🎉",
    "join_card_enabled": True,
    "join_dm_enabled": False,
    "leave_enabled": False,
    "leave_channel": "none",
    "leave_msg": "**{user}** ne server chhod diya hai.",
    "ban_enabled": False,
    "ban_channel": "none",
    "ban_msg": "🔨 **{user}** ko server se ban kar diya gaya hai.",
    "boost_enabled": False,
    "boost_channel": "none",
    "boost_msg": "🚀 Thank you {user} server ko **Nitro Boost** karne ke liye!",
    "card_layout": "classic",
    "card_avatar_shape": "circle",
    "card_bg_color": "#14171f",
    "card_accent_color": "#5865F2",
    "card_title": "WELCOME",
    "card_subtitle": "Member #{count}",
    "sticky_channel": "none",
    "sticky_text": "",
    "sticky_last_msg_id": None,
    "auto_responders": {},
    "autothread_channel": "none",
    "autothread_name": "Discussion - {user}",
    "autorole_target": "humans",
    "autorole_delay": 0,
    "autorole_ids": [],
    "temp_roles": [],
    "temp_vc_hub": "none",
    "temp_vc_active": [],
    "starboard_channel": "none",
    "starboard_threshold": 3,
    "starred_messages": [],
    "leveling_enabled": True,
    "xp_rate": 15,
    "levelup_channel": "none",
    "level_rewards": {},
    "user_xp": {},
    "automod_scam_links": False,
    "automod_attachments": False,
    "automod_autowarn": False,
    "autonick_format": "",
    "warn_limit": 3,
    "warn_punishment": "timeout",
    "warn_timeout_mins": 10,
    "mod_log_channel": "none",
    "cases": [],
    "user_warnings": {},
    "stats_members_vc": "none",
    "stats_boosts_vc": "none"
}

def load_db():
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, "w") as f:
            json.dump({}, f)
    try:
        with open(DB_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}

def save_db(data):
    with open(DB_FILE, "w") as f:
        json.dump(data, f, indent=4)

def get_cfg(guild_id):
    db = load_db()
    gid = str(guild_id)
    if gid not in db:
        db[gid] = DEFAULT_CFG.copy()
        save_db(db)
    else:
        for k, v in DEFAULT_CFG.items():
            if k not in db[gid]:
                db[gid][k] = v
    return db[gid]

# =====================================================================
# 3. PERSISTENT BUTTON ROLE & WELCOME CARD ENGINE
# =====================================================================
class KoyaRoleButton(discord.ui.DynamicItem[discord.ui.Button], template=r"koyarole:(?P<role_id>\d+)"):
    def __init__(self, role_id: int, label: str = "Get Role"):
        super().__init__(
            discord.ui.Button(label=label, style=discord.ButtonStyle.primary, custom_id=f"koyarole:{role_id}")
        )
        self.role_id = role_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls(role_id=int(match["role_id"]), label=item.label)

    async def callback(self, interaction: discord.Interaction):
        role = interaction.guild.get_role(self.role_id)
        if not role:
            return await interaction.response.send_message("❌ Role server mein nahi mila.", ephemeral=True)
        try:
            if role in interaction.user.roles:
                await interaction.user.remove_roles(role)
                await interaction.response.send_message(f"➖ **{role.name}** role hata diya gaya!", ephemeral=True)
            else:
                await interaction.user.add_roles(role)
                await interaction.response.send_message(f"✅ **{role.name}** role mil gaya!", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("⚠️ Bot ka role is role se upar rakhein!", ephemeral=True)

async def generate_welcome_card(member: discord.Member, cfg: dict) -> discord.File:
    width, height = 800, 300
    bg_hex = cfg.get("card_bg_color", "#14171f")
    accent_hex = cfg.get("card_accent_color", "#5865F2")
    layout = cfg.get("card_layout", "classic")
    shape = cfg.get("card_avatar_shape", "circle")

    img = Image.new("RGBA", (width, height), bg_hex)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, height - 8, width, height], fill=accent_hex)

    avatar_bytes = await member.display_avatar.with_size(256).read()
    avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((140, 140))

    if shape == "circle":
        mask = Image.new("L", (140, 140), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, 140, 140), fill=255)
        avatar.putalpha(mask)

    if layout == "left":
        av_pos, text_x = (50, 80), 220
    elif layout == "right":
        av_pos, text_x = (width - 190, 80), 50
    else:
        av_pos, text_x = (width // 2 - 70, 25), width // 2

    img.paste(avatar, av_pos, avatar)
    title_txt = cfg.get("card_title", "WELCOME").replace("{user}", member.name)
    sub_txt = cfg.get("card_subtitle", "Member #{count}").replace("{count}", str(member.guild.member_count)).replace("{user}", member.name)

    if layout == "classic":
        draw.text((text_x, 185), title_txt, fill="#ffffff", anchor="mm")
        draw.text((text_x, 220), f"{member.name} • {sub_txt}", fill="#a0aec0", anchor="mm")
    else:
        draw.text((text_x, 115), title_txt, fill="#ffffff")
        draw.text((text_x, 150), f"{member.name} — {sub_txt}", fill="#a0aec0")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return discord.File(buf, filename="welcome_card.png")
# =====================================================================
# 4. BOT ENGINE & BACKGROUND TASKS
# =====================================================================
async def get_dynamic_prefix(bot, message):
    if not message.guild:
        return "!"
    return get_cfg(message.guild.id).get("prefix", "!")

intents = discord.Intents.all()
bot = commands.Bot(command_prefix=get_dynamic_prefix, intents=intents, help_command=None)

@tasks.loop(seconds=30)
async def check_temp_roles():
    db = load_db()
    now = time.time()
    changed = False
    for gid, cfg in db.items():
        guild = bot.get_guild(int(gid))
        if not guild:
            continue
        remaining = []
        for entry in cfg.get("temp_roles", []):
            if now >= entry["expires_at"]:
                member = guild.get_member(int(entry["user_id"]))
                role = guild.get_role(int(entry["role_id"]))
                if member and role:
                    try:
                        await member.remove_roles(role, reason="Temp Role Expired")
                    except Exception:
                        pass
                changed = True
            else:
                remaining.append(entry)
        cfg["temp_roles"] = remaining
    if changed:
        save_db(db)

@bot.event
async def on_ready():
    bot.add_dynamic_items(KoyaRoleButton)
    if not check_temp_roles.is_running():
        check_temp_roles.start()
    await bot.tree.sync()
    print(f"Bot Online: {bot.user.name}")

async def update_server_stats(guild: discord.Guild):
    cfg = get_cfg(guild.id)
    if cfg["stats_members_vc"] != "none":
        vc = guild.get_channel(int(cfg["stats_members_vc"]))
        if vc:
            try:
                await vc.edit(name=f"Members: {guild.member_count}")
            except Exception:
                pass
    if cfg["stats_boosts_vc"] != "none":
        vc = guild.get_channel(int(cfg["stats_boosts_vc"]))
        if vc:
            try:
                await vc.edit(name=f"Boosts: {guild.premium_subscription_count}")
            except Exception:
                pass
# Temporary Voice (Join to Create VC)
@bot.event
async def on_voice_state_update(member, before, after):
    db = load_db()
    cfg = get_cfg(member.guild.id)
    gid = str(member.guild.id)

    if after.channel and str(after.channel.id) == str(cfg.get("temp_vc_hub")):
        overwrites = {
            member.guild.default_role: discord.PermissionOverwrite(connect=True),
            member: discord.PermissionOverwrite(manage_channels=True, move_members=True, connect=True)
        }
        new_vc = await member.guild.create_voice_channel(
            name=f"{member.display_name}'s VC",
            category=after.channel.category,
            overwrites=overwrites
        )
        await member.move_to(new_vc)
        cfg["temp_vc_active"].append(new_vc.id)
        db[gid] = cfg
        save_db(db)

    if before.channel and before.channel.id in cfg.get("temp_vc_active", []):
        if len(before.channel.members) == 0:
            try:
                await before.channel.delete(reason="Empty Temp VC")
            except Exception:
                pass
            cfg["temp_vc_active"].remove(before.channel.id)
            db[gid] = cfg
            save_db(db)

# Starboard System
@bot.event
async def on_raw_reaction_add(payload):
    if str(payload.emoji) != "⭐" or not payload.guild_id:
        return
    db = load_db()
    cfg = get_cfg(payload.guild_id)
    sb_ch_id = cfg.get("starboard_channel", "none")
    if sb_ch_id == "none" or payload.message_id in cfg["starred_messages"]:
        return

    guild = bot.get_guild(payload.guild_id)
    channel = guild.get_channel(payload.channel_id)
    if not channel:
        return
    message = await channel.fetch_message(payload.message_id)
    if message.author.bot:
        return

    star_count = sum(r.count for r in message.reactions if str(r.emoji) == "⭐")
    if star_count >= int(cfg.get("starboard_threshold", 3)):
        sb_ch = guild.get_channel(int(sb_ch_id))
        if sb_ch:
            embed = discord.Embed(description=message.content or "*[Media]*", color=0xffd700)
            embed.set_author(name=message.author.display_name, icon_url=message.author.display_avatar.url)
            embed.add_field(name="Source", value=f"[Jump to Message]({message.jump_url})")
            if message.attachments:
                embed.set_image(url=message.attachments.url)
            await sb_ch.send(content=f"⭐ **{star_count}** | {channel.mention}", embed=embed)
            cfg["starred_messages"].append(payload.message_id)
            db[str(payload.guild_id)] = cfg
            save_db(db)
# Member Join: Auto-Nick, Welcome Card, DM & Delayed Auto-Roles
@bot.event
async def on_member_join(member):
    cfg = get_cfg(member.guild.id)
    await update_server_stats(member.guild)

    nick_fmt = cfg.get("autonick_format", "").strip()
    if nick_fmt and not member.bot:
        try:
            new_nick = nick_fmt.replace("{user}", member.name)[:32]
            await member.edit(nick=new_nick)
        except Exception:
            pass

    if cfg["join_enabled"] and cfg["join_channel"] != "none":
        ch = bot.get_channel(int(cfg["join_channel"]))
        if ch:
            msg = cfg["join_msg"].replace("{user}", member.mention).replace("{server}", member.guild.name)
            if cfg.get("join_card_enabled"):
                card = await generate_welcome_card(member, cfg)
                await ch.send(content=msg, file=card)
            else:
                await ch.send(content=msg)

    if cfg.get("join_dm_enabled"):
        try:
            await member.send(f"Welcome to **{member.guild.name}**!")
        except Exception:
            pass

    if cfg["autorole_ids"]:
        target = cfg.get("autorole_target", "humans")
        if (target == "humans" and not member.bot) or (target == "bots" and member.bot) or (target == "everyone"):
            delay = int(cfg.get("autorole_delay", 0))
            if delay > 0:
                await asyncio.sleep(delay)
            roles = [member.guild.get_role(int(rid)) for rid in cfg["autorole_ids"] if member.guild.get_role(int(rid))]
            if roles:
                try:
                    await member.add_roles(*roles)
                except Exception:
                    pass

# Member Leave, Ban & Nitro Boost Events
@bot.event
async def on_member_remove(member):
    cfg = get_cfg(member.guild.id)
    await update_server_stats(member.guild)
    if cfg["leave_enabled"] and cfg["leave_channel"] != "none":
        ch = bot.get_channel(int(cfg["leave_channel"]))
        if ch:
            await ch.send(cfg["leave_msg"].replace("{user}", member.name).replace("{server}", member.guild.name))

@bot.event
async def on_member_ban(guild, user):
    cfg = get_cfg(guild.id)
    if cfg["ban_enabled"] and cfg["ban_channel"] != "none":
        ch = bot.get_channel(int(cfg["ban_channel"]))
        if ch:
            await ch.send(cfg["ban_msg"].replace("{user}", user.name).replace("{server}", guild.name))

@bot.event
async def on_member_update(before, after):
    if before.premium_since is None and after.premium_since is not None:
        cfg = get_cfg(after.guild.id)
        await update_server_stats(after.guild)
        if cfg["boost_enabled"] and cfg["boost_channel"] != "none":
            ch = bot.get_channel(int(cfg["boost_channel"]))
            if ch:
                await ch.send(cfg["boost_msg"].replace("{user}", after.mention).replace("{server}", after.guild.name))
# Moderation Case Logger & Escalation Engine
async def record_mod_case(guild, moderator, target, action_type, reason, channel=None):
    db = load_db()
    cfg = get_cfg(guild.id)
    tz = ZoneInfo(cfg.get("timezone", "Asia/Kolkata"))
    now_str = datetime.now(tz).strftime("%Y-%m-%d %I:%M %p")

    case_id = len(cfg["cases"]) + 1
    cfg["cases"].append({
        "id": case_id,
        "action": action_type,
        "user": f"{target.name} ({target.id})",
        "mod": moderator.name,
        "reason": reason,
        "time": now_str
    })

    if cfg["mod_log_channel"] != "none":
        log_ch = bot.get_channel(int(cfg["mod_log_channel"]))
        if log_ch:
            embed = discord.Embed(title=f"Case #{case_id} | {action_type}", color=0x5865F2)
            embed.add_field(name="User", value=f"{target.mention} (`{target.id}`)", inline=True)
            embed.add_field(name="Moderator", value=moderator.mention, inline=True)
            embed.add_field(name="Reason", value=reason, inline=False)
            embed.set_footer(text=f"Time ({cfg.get('timezone')}): {now_str}")
            await log_ch.send(embed=embed)

    if action_type == "WARN":
        uid = str(target.id)
        warns = cfg["user_warnings"].get(uid, 0) + 1
        cfg["user_warnings"][uid] = warns
        limit = int(cfg.get("warn_limit", 3))
        if warns >= limit:
            punish = cfg.get("warn_punishment", "timeout")
            mins = int(cfg.get("warn_timeout_mins", 10))
            try:
                if punish == "timeout":
                    await target.timeout(timedelta(minutes=mins), reason=f"Reached {limit} warnings")
                elif punish == "kick":
                    await target.kick(reason=f"Reached {limit} warnings")
                elif punish == "ban":
                    await target.ban(reason=f"Reached {limit} warnings")
                cfg["user_warnings"][uid] = 0
                if channel:
                    await channel.send(f"**{target.name}** reached {limit} warnings -> **{punish.upper()}** applied!")
            except Exception:
                pass

    db[str(guild.id)] = cfg
    save_db(db)
    return case_id

# Message Event: Automod, Auto-Threads, Auto-Responders, Sticky & XP
@bot.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return
    db = load_db()
    cfg = get_cfg(message.guild.id)
    gid = str(message.guild.id)
    txt = message.content.lower()

    if not message.author.guild_permissions.administrator:
        scam = cfg["automod_scam_links"] and ("discord.gg/" in txt or "free-nitro" in txt or "http://" in txt)
        att_spam = cfg["automod_attachments"] and len(message.attachments) > 3
        if scam or att_spam:
            try:
                await message.delete()
                reason = "Scam/Invite Link" if scam else "Attachment Spam"
                await message.channel.send(f"{message.author.mention}, {reason} blocked!", delete_after=4)
                if cfg["automod_autowarn"]:
                    await record_mod_case(message.guild, message.guild.me, message.author, "WARN", f"Automod: {reason}", message.channel)
                return
            except Exception:
                pass

    if str(message.channel.id) == str(cfg.get("autothread_channel")):
        try:
            t_name = cfg.get("autothread_name", "Discussion - {user}").replace("{user}", message.author.display_name)[:90]
            await message.create_thread(name=t_name)
        except Exception:
            pass
    for trigger, reply in cfg.get("auto_responders", {}).items():
        if trigger.lower() in txt:
            await message.channel.send(reply)
            break

    if str(message.channel.id) == str(cfg.get("sticky_channel")) and cfg.get("sticky_text"):
        last_id = cfg.get("sticky_last_msg_id")
        if last_id:
            try:
                old_msg = await message.channel.fetch_message(int(last_id))
                await old_msg.delete()
            except Exception:
                pass
        new_sticky = await message.channel.send(f"📌 **Sticky:** {cfg['sticky_text']}")
        cfg["sticky_last_msg_id"] = new_sticky.id
        db[gid] = cfg
        save_db(db)

    if cfg.get("leveling_enabled"):
        uid = str(message.author.id)
        old_xp = cfg["user_xp"].get(uid, 0)
        old_lvl = old_xp // 100
        new_xp = old_xp + int(cfg.get("xp_rate", 15))
        new_lvl = new_xp // 100
        cfg["user_xp"][uid] = new_xp
        if new_lvl > old_lvl:
            rid = cfg["level_rewards"].get(str(new_lvl))
            if rid:
                role = message.guild.get_role(int(rid))
                if role:
                    try:
                        await message.author.add_roles(role)
                    except Exception:
                        pass
            lch = bot.get_channel(int(cfg["levelup_channel"])) if cfg["levelup_channel"] != "none" else message.channel
            if lch:
                await lch.send(f"🎉 GG {message.author.mention}! You reached **Level {new_lvl}**!")
        db[gid] = cfg
        save_db(db)

    await bot.process_commands(message)

# Slash & Hybrid Commands
@bot.hybrid_command(name="prefix", description="Check or change bot prefix")
async def prefix_cmd(ctx, new_prefix: str = None):
    db = load_db()
    cfg = get_cfg(ctx.guild.id)
    if new_prefix and ctx.author.guild_permissions.administrator:
        cfg["prefix"] = new_prefix[:5]
        db[str(ctx.guild.id)] = cfg
        save_db(db)
        await ctx.send(f"Prefix updated to `{cfg['prefix']}`!")
    else:
        await ctx.send(f"Current prefix is **`{cfg['prefix']}`**.")

@bot.tree.command(name="temprole", description="Give a temporary role for X minutes")
@app_commands.checks.has_permissions(manage_roles=True)
async def temprole_slash(interaction: discord.Interaction, member: discord.Member, role: discord.Role, minutes: int):
    db = load_db()
    cfg = get_cfg(interaction.guild.id)
    try:
        await member.add_roles(role)
        cfg["temp_roles"].append({"user_id": str(member.id), "role_id": str(role.id), "expires_at": time.time() + (minutes * 60)})
        db[str(interaction.guild.id)] = cfg
        save_db(db)
        await interaction.response.send_message(f"**{member.display_name}** received **{role.name}** for **{minutes} mins**!")
    except discord.Forbidden:
        await interaction.response.send_message("Move the bot role above this role!", ephemeral=True)

@bot.tree.command(name="warn", description="Warn a member and log a moderation case")
@app_commands.checks.has_permissions(manage_messages=True)
async def warn_slash(interaction: discord.Interaction, member: discord.Member, reason: str = "Rules violation"):
    cid = await record_mod_case(interaction.guild, interaction.user, member, "WARN", reason, interaction.channel)
    await interaction.response.send_message(f"**{member.name}** warned (Case **#{cid}**).")

@bot.tree.command(name="rank", description="Check your Level and XP")
async def rank_slash(interaction: discord.Interaction, member: discord.Member = None):
    target = member or interaction.user
    cfg = get_cfg(interaction.guild.id)
    xp = cfg["user_xp"].get(str(target.id), 0)
    await interaction.response.send_message(f"**{target.display_name}** — Level: **{xp // 100}** | XP: **{xp}**")
# =====================================================================
# 5. QUART WEB DASHBOARD + KEEP-ALIVE HEALTH ROUTE
# =====================================================================
app = Quart(__name__)
app.secret_key = SECRET_KEY

def is_admin(guild_id):
    for g in session.get("guilds", []):
        if str(g["id"]) == str(guild_id):
            p = int(g["permissions"])
            if (p & 0x8) == 0x8 or (p & 0x20) == 0x20:
                return True
    return False

@app.route("/health")
async def health():
    return {"status": "online", "bot": str(bot.user)}, 200

@app.route("/")
async def index():
    invite = f"https://discord.com{CLIENT_ID}&permissions=8&scope=bot%20applications.commands"
    login = f"https://discord.com{CLIENT_ID}&redirect_uri={REDIRECT_URI}&response_type=code&scope=identify%20guilds"
    return await render_template("index.html", invite_url=invite, login_url=login, user=session.get("user"))

@app.route("/callback")
async def callback():
    code = request.args.get("code")
    if not code:
        return redirect("/")
    data = {"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT_URI}
    async with aiohttp.ClientSession() as http:
        async with http.post("https://discord.com", data=data) as resp:
            token = (await resp.json()).get("access_token")
        if not token:
            return redirect("/")
        headers = {"Authorization": f"Bearer {token}"}
        async with http.get("https://discord.com", headers=headers) as resp:
            session["user"] = await resp.json()
        async with http.get("https://discord.com/guilds", headers=headers) as resp:
            session["guilds"] = await resp.json()
    return redirect("/servers")

@app.route("/servers")
async def servers():
    if "user" not in session:
        return redirect("/")
    bot_guilds = {str(g.id) for g in bot.guilds}
    admin_guilds = []
    for g in session.get("guilds", []):
        p = int(g["permissions"])
        if (p & 0x8) == 0x8 or (p & 0x20) == 0x20:
            g["bot_in"] = str(g["id"]) in bot_guilds
            admin_guilds.append(g)
    invite_base = f"https://discord.com{CLIENT_ID}&permissions=8&scope=bot%20applications.commands&guild_id="
    return await render_template("servers.html", guilds=admin_guilds, invite_base=invite_base, user=session["user"])
@app.route("/dashboard/<int:guild_id>", methods=["GET", "POST"])
async def dashboard(guild_id):
    if "user" not in session or not is_admin(guild_id):
        return redirect("/servers")
    guild = bot.get_guild(guild_id)
    if not guild:
        return redirect("/servers")

    db = load_db()
    cfg = get_cfg(guild_id)
    gid = str(guild_id)
    saved_msg = None

    if request.method == "POST":
        form = await request.form
        sec = form.get("section")

        if sec == "general":
            cfg["prefix"] = form.get("prefix", "!")[:5]
            cfg["language"] = form.get("language", "hinglish")
            cfg["timezone"] = form.get("timezone", "Asia/Kolkata")
            saved_msg = "General Settings saved!"

        elif sec == "welcome":
            cfg["join_enabled"] = "join_enabled" in form
            cfg["join_channel"] = form.get("join_channel", "none")
            cfg["join_msg"] = form.get("join_msg", "")
            cfg["join_card_enabled"] = "join_card_enabled" in form
            cfg["join_dm_enabled"] = "join_dm_enabled" in form
            cfg["card_layout"] = form.get("card_layout", "classic")
            cfg["card_avatar_shape"] = form.get("card_avatar_shape", "circle")
            cfg["card_title"] = form.get("card_title", "WELCOME")
            cfg["card_accent_color"] = form.get("card_accent_color", "#5865F2")
            cfg["leave_enabled"] = "leave_enabled" in form
            cfg["leave_channel"] = form.get("leave_channel", "none")
            cfg["leave_msg"] = form.get("leave_msg", "")
            cfg["ban_enabled"] = "ban_enabled" in form
            cfg["ban_channel"] = form.get("ban_channel", "none")
            cfg["ban_msg"] = form.get("ban_msg", "")
            cfg["boost_enabled"] = "boost_enabled" in form
            cfg["boost_channel"] = form.get("boost_channel", "none")
            cfg["boost_msg"] = form.get("boost_msg", "")
            saved_msg = "Greetings & Card saved!"

        elif sec == "messaging":
            cfg["sticky_channel"] = form.get("sticky_channel", "none")
            cfg["sticky_text"] = form.get("sticky_text", "").strip()
            cfg["autothread_channel"] = form.get("autothread_channel", "none")
            cfg["autothread_name"] = form.get("autothread_name", "Discussion - {user}")
            trig = form.get("ar_trigger", "").strip()
            resp = form.get("ar_response", "").strip()
            if trig and resp:
                cfg["auto_responders"][trig] = resp
            saved_msg = "Messaging settings saved!"

        elif sec == "roles":
            cfg["autorole_target"] = form.get("autorole_target", "humans")
            cfg["autorole_delay"] = int(form.get("autorole_delay", 0))
            cfg["autorole_ids"] = form.getlist("autorole_ids")
            btn_ch = form.get("btn_channel")
            btn_role = form.get("btn_role")
            btn_label = form.get("btn_label", "").strip()
            if btn_ch and btn_ch != "none" and btn_role and btn_role != "none" and btn_label:
                ch = bot.get_channel(int(btn_ch))
                if ch:
                    try:
                        view = discord.ui.View(timeout=None)
                        view.add_item(KoyaRoleButton(role_id=int(btn_role), label=btn_label))
                        await ch.send(embed=discord.Embed(title="Role Selection", description="Click button to toggle role:", color=0x5865F2), view=view)
                    except Exception:
                        pass
            saved_msg = "Roles updated!"

        elif sec == "engagement":
            cfg["temp_vc_hub"] = form.get("temp_vc_hub", "none")
            cfg["starboard_channel"] = form.get("starboard_channel", "none")
            cfg["starboard_threshold"] = int(form.get("starboard_threshold", 3))
            cfg["leveling_enabled"] = "leveling_enabled" in form
            cfg["xp_rate"] = int(form.get("xp_rate", 15))
            lvl_num = form.get("reward_level", "").strip()
            lvl_role = form.get("reward_role", "none")
            if lvl_num.isdigit() and lvl_role != "none":
                cfg["level_rewards"][lvl_num] = lvl_role
            saved_msg = "Engagement settings saved!"

        elif sec == "moderation":
            cfg["automod_scam_links"] = "automod_scam_links" in form
            cfg["automod_attachments"] = "automod_attachments" in form
            cfg["automod_autowarn"] = "automod_autowarn" in form
            cfg["autonick_format"] = form.get("autonick_format", "")
            cfg["warn_limit"] = int(form.get("warn_limit", 3))
            cfg["warn_punishment"] = form.get("warn_punishment", "timeout")
            cfg["warn_timeout_mins"] = int(form.get("warn_timeout_mins", 10))
            cfg["mod_log_channel"] = form.get("mod_log_channel", "none")
            saved_msg = "Moderation settings saved!"

        elif sec == "stats":
            cfg["stats_members_vc"] = form.get("stats_members_vc", "none")
            cfg["stats_boosts_vc"] = form.get("stats_boosts_vc", "none")
            await update_server_stats(guild)
            saved_msg = "Live Stats updated!"

        db[gid] = cfg
        save_db(db)

    text_channels = [c for c in guild.text_channels]
    voice_channels = [v for v in guild.voice_channels]
    roles = [r for r in guild.roles if r.name != "@everyone" and not r.managed]
    return await render_template("dashboard.html", guild=guild, cfg=cfg, channels=text_channels, voice_channels=voice_channels, roles=roles, saved_msg=saved_msg)

@app.route("/logout")
async def logout():
    session.clear()
    return redirect("/")

async def main():
    await asyncio.gather(bot.start(BOT_TOKEN), app.run_task(host="0.0.0.0", port=PORT))

if __name__ == "__main__":
    asyncio.run(main())
