import discord
from discord.ext import commands, tasks
from discord.ui import View, Select, Button, Modal, TextInput
import asyncio
import json
import os
import re
import aiohttp
from datetime import datetime
import webserver

# ----------------------------- CONFIG -----------------------------
TOKEN = "MTQ0MzIyODg3OTcxMDk3ODA0OA.GNZdQf.2vk5FDNhKm8UjJxVpofgUXjRzEVNCIIwuJdtV4"

SUPPORT_ROLE_ID = 1447201794546728960
ADMIN_ROLE_IDS = [
    1430598482376523978,
    1430597627447214221,
    1447222289438343239,
    1430597077552988243
]

TICKET_CATEGORY_ID = 1430592456251932703
LOG_CHANNEL_ID = 1447656535986798603
FEEDBACK_CHANNEL_ID = 1448312366055034930

VOICE_CHANNELS_TRACKED = [1430595558422216756, 1430595452868497619]
SUPPORT_VOICE_CHANNELS = [1453084859885944832,1453088268315791490,1453088314956582952,1453088345617076295]
DATA_FILE = "voice_activity.json"



# ----------------------------- BOT SETUP -----------------------------
intents = discord.Intents.all()
bot = commands.Bot(command_prefix="!", intents=intents)

# ----------------------------- HELPERS -----------------------------
def is_admin(member: discord.Member):
    return any(role.id in ADMIN_ROLE_IDS for role in member.roles)

def save_voice_time():
    with open(DATA_FILE, "w") as f:
        json.dump({str(k): v for k, v in voice_time.items()}, f)

# ----------------------------- VOICE TRACKER -----------------------------
if os.path.exists(DATA_FILE):
    with open(DATA_FILE, "r") as f:
        voice_time = json.load(f)
else:
    voice_time = {}
voice_time = {int(k): int(v) for k, v in voice_time.items()}
voice_join_time = {}

@bot.event
async def on_voice_state_update(member, before, after):
    before_id = before.channel.id if before.channel else None
    after_id = after.channel.id if after.channel else None

    if (not before.channel or before_id not in VOICE_CHANNELS_TRACKED) and after_id in VOICE_CHANNELS_TRACKED:
        voice_join_time[member.id] = datetime.utcnow()
    elif before_id in VOICE_CHANNELS_TRACKED and (not after.channel or after_id not in VOICE_CHANNELS_TRACKED):
        join_time = voice_join_time.pop(member.id, None)
        if join_time:
            seconds = int((datetime.utcnow() - join_time).total_seconds())
            voice_time[member.id] = voice_time.get(member.id, 0) + seconds
            save_voice_time()

    if after.channel and after.channel.id in SUPPORT_VOICE_CHANNELS:
        await asyncio.sleep(5)
        if not member.voice or member.voice.channel.id not in SUPPORT_VOICE_CHANNELS:
            return

        guild = member.guild
        overwrites = {guild.default_role: discord.PermissionOverwrite(connect=False),
                      member: discord.PermissionOverwrite(connect=True)}
        for role_id in ADMIN_ROLE_IDS:
            role = guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(connect=True)
        support_role = guild.get_role(SUPPORT_ROLE_ID)
        if support_role:
            overwrites[support_role] = discord.PermissionOverwrite(connect=True)

        category = after.channel.category
        private_channel = await guild.create_voice_channel(
            name=f"private-{member.name}",
            overwrites=overwrites,
            category=category
        )
        await member.move_to(private_channel)
        try:
            await bot.wait_for('voice_state_update', check=lambda m,b,a: len(private_channel.members)==0)
            await private_channel.delete()
        except: pass

# ----------------------------- EVENTS -----------------------------
@bot.event
async def on_ready():
    print(f"✅ Bot έτοιμο: {bot.user}")
    update_poll_results.start()

AUTO_ROLE_NAME = "💤〢Nova"

@bot.event
async def on_member_join(member):
    # --- Auto Role ---
    role = discord.utils.get(member.guild.roles, name=AUTO_ROLE_NAME)
    if role:
        try:
            await member.add_roles(role)
            print(f"✅ Auto role '{role.name}' added to {member.name}")
        except Exception as e:
            print(f"❌ Failed to add auto role: {e}")

    # --- Join Log ---
    channel = bot.get_channel(JOIN_LEAVE_LOG_CHANNEL)
    await channel.send(f"👋 {member.mention} joined the server.")

    # --- Invite Tracking ---
    guild = member.guild
    before_invites = invite_data.get(str(guild.id), {})
    after_invites = await guild.invites()
    used_invite = None

    for inv in after_invites:
        if inv.code in before_invites:
            if inv.uses > before_invites[inv.code]:
                used_invite = inv
                break
        else:
            used_invite = inv
            break

    # Αποθήκευση νέων αριθμών
    invite_data[str(guild.id)] = {inv.code: inv.uses for inv in after_invites}
    save_invites()

    if used_invite and used_invite.inviter:
        inviter = used_invite.inviter
        await channel.send(f"🎉 {inviter.mention} προσκάλεσε τον {member.mention}!")
        # Παράδειγμα: δίνουμε role αν φτάσει τα 5 invites
        role = discord.utils.get(guild.roles, name="Top Inviter")
        inviter_invites = sum(1 for inv in after_invites if inv.inviter == inviter)
        if role and inviter_invites >= 5:
            try:
                await inviter.add_roles(role)
                await channel.send(f"🏅 {inviter.mention} πήρε το role **{role.name}** για τις προσκλήσεις του!")
            except: pass


@bot.event
async def on_message(message):
    if message.author.bot: return
    # Moderation
    if any(word in message.content.lower() for word in ["shit","fuck"]):
        await message.delete()
        await message.channel.send(f"{message.author.mention} - don't use that word!")
    if len(message.mentions) > 5:
        await message.delete()
        await message.channel.send(f"{message.author.mention} - Too many mentions!")
    await bot.process_commands(message)

# ----------------------------- COMMANDS -----------------------------
@bot.command()
@commands.has_permissions(administrator=True)
async def reset_activity(ctx, role: discord.Role = None):
    global voice_time
    if role:
        for member in role.members:
            voice_time[member.id] = 0
    else:
        voice_time = {user_id: 0 for user_id in voice_time.keys()}
    save_voice_time()
    await ctx.send(f"✅ Voice activity reset {'για όλα τα μέλη με role **'+role.name+'**' if role else 'για όλα τα μέλη'}!")

@bot.command()
@commands.has_permissions(administrator=True)
async def invites(ctx, member: discord.Member=None):
    member = member or ctx.author
    invites = await ctx.guild.invites()
    total = sum(inv.uses for inv in invites if inv.inviter==member)
    await ctx.send(f"{member.mention} έχει {total} προσκλήσεις.")

@bot.command()
async def ping(ctx):
    await ctx.send(f"Pong! 🏓 {round(bot.latency*1000)}ms")

@bot.command()
async def say(ctx, *, message=None):
    files = [await a.to_file() for a in ctx.message.attachments]
    await ctx.send(content=message, files=files)

@bot.command()
@commands.has_permissions(manage_emojis=True)
async def addemoji(ctx, *, emoji: str):
    match = re.match(r'<(a?):(\w+):(\d+)>', emoji)
    if not match:
        await ctx.send("❌ Μη έγκυρο custom emoji."); return
    animated,name,emoji_id = match.groups(); emoji_id=int(emoji_id)
    existing = discord.utils.get(ctx.guild.emojis,id=emoji_id)
    if existing:
        msg = await ctx.send(existing); await msg.add_reaction(existing); return
    url = f"https://cdn.discordapp.com/emojis/{emoji_id}.{'gif' if animated else 'png'}"
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as resp:
            if resp.status != 200: await ctx.send("❌ Δεν μπόρεσα να κατεβάσω το emoji."); return
            image = await resp.read()
    try: new_emoji = await ctx.guild.create_custom_emoji(name=name,image=image)
    except discord.Forbidden: await ctx.send("❌ Δεν έχω permission για Manage Emojis."); return
    except discord.HTTPException: await ctx.send("❌ Το server έφτασε το όριο emojis."); return
    msg = await ctx.send(new_emoji); await msg.add_reaction(new_emoji)

@bot.command()
@commands.has_permissions(administrator=True)
async def dm(ctx, *, message):
    sent_count = 0
    for member in ctx.guild.members:
        if not member.bot:
            try:
                dm_channel = member.dm_channel or await member.create_dm()
                await dm_channel.send(f"{member.mention}, {message}")
                sent_count += 1
            except: continue
    await ctx.send(f"✅ DM στάλθηκαν σε {sent_count} χρήστες!")

@bot.command()
@commands.has_permissions(administrator=True)
async def dmdelete(ctx):
    deleted_count=0
    for member in ctx.guild.members:
        if member.bot: continue
        try:
            dm = member.dm_channel or await member.create_dm()
            async for msg in dm.history(limit=100):
                if msg.author==bot.user:
                    await msg.delete(); deleted_count+=1
        except: continue
    await ctx.send(f"✅ Διαγράφηκαν {deleted_count} μηνύματα από DMs!")

@bot.command()
async def addrole(ctx, role:discord.Role, member:discord.Member):
    await member.add_roles(role)
    await ctx.send(f"✅ {role.name} added to {member.mention}")

@bot.command()
async def removerole(ctx, role:discord.Role, member:discord.Member):
    await member.remove_roles(role)
    await ctx.send(f"✅ {role.name} removed from {member.mention}")

@bot.command()
async def lock(ctx, channel:discord.TextChannel=None):
    channel = channel or ctx.channel
    await channel.set_permissions(ctx.guild.default_role,send_messages=False)
    await ctx.send(f"🔒 {channel.mention} locked")

@bot.command()
async def unlock(ctx, channel:discord.TextChannel=None):
    channel = channel or ctx.channel
    await channel.set_permissions(ctx.guild.default_role,send_messages=True)
    await ctx.send(f"🔓 {channel.mention} unlocked")

@bot.command()
@commands.has_permissions(manage_messages=True)
async def purge(ctx, number:int):
    deleted = await ctx.channel.purge(limit=number+1)
    await ctx.send(f"🧹 Deleted {len(deleted)-1} messages.", delete_after=5)

@bot.command()
async def roles(ctx, member:discord.Member=None):
    member = member or ctx.author
    roles = [r.mention for r in member.roles if r!=ctx.guild.default_role]
    await ctx.send(f"{member.mention} έχει τα roles: {', '.join(roles) if roles else 'Κανένα'}")

@bot.command()
async def activity(ctx, role:discord.Role):
    if not any(r.id in ADMIN_ROLE_IDS for r in ctx.author.roles):
        await ctx.send("❌ Δεν έχεις άδεια να δεις το activity."); return
    msg = f"**Voice activity για role {role.name}:**\n"
    for member in role.members:
        total = voice_time.get(member.id, 0)
        hours, remainder = divmod(total, 3600)
        minutes, seconds = divmod(remainder, 60)
        msg += f"{member.display_name}: {hours}h {minutes}m {seconds}s\n"
    await ctx.send(msg)


# ----------------------------- FEEDBACK ----------------------------

RATING_CHANNEL_ID = 1448312366055034930  # βάλε εδώ το ID του rating channel



@bot.command()
async def feedback(ctx, rating: int, *, comment: str):
    """Στέλνει feedback στο rating channel"""
    if rating < 1 or rating > 5:
        await ctx.send("Η βαθμολογία πρέπει να είναι από 1 έως 5.")
        return

    embed = discord.Embed(
        title="Νέο Feedback!",
        color=discord.Color.blue(),
        timestamp=datetime.utcnow()
    )
    embed.add_field(name="User", value=ctx.author.mention, inline=True)
    embed.add_field(name="Rating", value="⭐"*rating + f" ({rating}/5)", inline=True)
    embed.add_field(name="Comment", value=comment, inline=False)

    channel = bot.get_channel(RATING_CHANNEL_ID)
    if channel:
        await channel.send(embed=embed)
        await ctx.send("Το feedback σου στάλθηκε με επιτυχία!", ephemeral=True)
    else:
        await ctx.send("Το κανάλι για feedback δεν βρέθηκε.")
















# ----------------------------- POLL -----------------------------
@bot.command()
@commands.has_permissions(administrator=True)
async def poll(ctx, option1:str, option2:str, *, question:str):
    emojis=["✔","❌"]
    description=f"{emojis[0]} {option1}\n{emojis[1]} {option2}"
    embed = discord.Embed(title=f"📊 {question}",description=description,color=discord.Color.blue())
    embed.set_footer(text="Vote with emoji below! Live results updating.")
    msg = await ctx.send(embed=embed)
    for e in emojis: await msg.add_reaction(e)

@tasks.loop(seconds=10)
async def update_poll_results():
    for guild in bot.guilds:
        for channel in guild.text_channels:
            try:
                async for msg in channel.history(limit=50):
                    if msg.author==bot.user and msg.embeds:
                        embed=msg.embeds[0]
                        if "Vote with emoji below!" in embed.footer.text:
                            reactions={r.emoji:r.count-1 for r in msg.reactions}
                            new_desc=""
                            for line in embed.description.split("\n"):
                                emoji,*text=line.split()
                                count=reactions.get(emoji,0)
                                new_desc+=f"{emoji} {' '.join(text)} - {count} votes\n"
                            new_embed=discord.Embed(title=embed.title,description=new_desc.strip(),color=discord.Color.blue())
                            new_embed.set_footer(text=embed.footer.text)
                            await msg.edit(embed=new_embed)
            except: continue








TICKET_PANEL_CHANNEL_ID = 1430600081341415576
TICKET_CATEGORY_ID = 1430592456251932703
LOG_CHANNEL_ID = 1447656535986798603

ADMIN_ROLE_IDS = [
    1430598482376523978,
    1430597627447214221,
    1447222289438343239,
    1430597077552988243
]

THUMBNAIL_GIF = "https://cdn.discordapp.com/attachments/1452671984948477962/1454471257872400628/yourgif.gif"



# ================= CLOSE BUTTON =================
class CloseTicket(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="🔒 Close Ticket",
        style=discord.ButtonStyle.danger,
        custom_id="close_ticket"
    )
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        # permission check
        if not any(role.id in ADMIN_ROLE_IDS for role in interaction.user.roles):
            return await interaction.response.send_message(
                "❌ Δεν έχεις permission.",
                ephemeral=True
            )

        log = interaction.guild.get_channel(LOG_CHANNEL_ID)
        if log:
            await log.send(
                f"📁 Ticket `{interaction.channel.name}` closed by {interaction.user.mention}"
            )

        await interaction.channel.delete(reason="Ticket closed")


# ================= DROPDOWN =================
class TicketDropdown(Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Support", emoji="🛠", value="support"),
            discord.SelectOption(label="Purchase", emoji="💰", value="purchase"),
            discord.SelectOption(label="Contact Owner", emoji="📩", value="contact")
        ]

        super().__init__(
            placeholder="choose category...",
            options=options,
            custom_id="ticket_dropdown"
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        guild = interaction.guild
        user = interaction.user
        category = guild.get_channel(TICKET_CATEGORY_ID)

        if not category:
            return await interaction.followup.send(
                "❌ Ticket category δεν βρέθηκε.",
                ephemeral=True
            )

        for ch in category.text_channels:
            if ch.name.endswith(str(user.id)):
                return await interaction.followup.send(
                    f"❌ Έχεις ήδη ticket: {ch.mention}",
                    ephemeral=True
                )

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(view_channel=True)
        }

        for rid in ADMIN_ROLE_IDS:
            role = guild.get_role(rid)
            if role:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True
                )

        channel = await guild.create_text_channel(
            name=f"ticket-{self.values[0]}-{user.id}",
            category=category,
            overwrites=overwrites
        )

        embed = discord.Embed(
            title="🎟️ Ticket Opened",
            description=(
                f"{user.mention}\n\n"
                "📩 Περιέγραψε το πρόβλημά σου.\n"
                "⏳ Το staff θα σε εξυπηρετήσει σύντομα."
            ),
            color=discord.Color.dark_theme()
        )

        embed.set_thumbnail(url=THUMBNAIL_GIF)

        await channel.send(embed=embed, view=CloseTicket())



        embed.set_author(name="NV Security", icon_url=THUMBNAIL_GIF)

        await channel.send(embed=embed, view=CloseTicket())
        await interaction.followup.send(
            f"✅ Ticket created: {channel.mention}",
            ephemeral=True
        )

# ================= PANEL VIEW =================
class TicketPanel(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketDropdown())

# ================= COMMAND =================
@bot.command()
@commands.has_permissions(administrator=True)
async def ticketpanel(ctx):
    embed = discord.Embed(
        title="NV | Tickets",
        description=(
            "**ΓΙΑ ΤΗΝ ΑΜΕΣΗ ΕΞΥΠΗΡΕΤΗΣΗ ΣΑΣ**\n\n"
            "**ΑΝΟΙΞΤΕ ΕΝΑ TICKET**\n"
            "επιλέγοντας κατηγορία από το dropdown menu."
        ),
        color=discord.Color.dark_theme()
    )

    embed.set_thumbnail(url=THUMBNAIL_GIF)

    await ctx.send(embed=embed, view=TicketPanel())



# ----------------------------- STAFF APPLICATION -----------------------------
class ApplicationDropdown(Select):
    def __init__(self):
        options=[
            discord.SelectOption(label="Admin",emoji="👑",description="Apply for Admin"),
            discord.SelectOption(label="Moderator",emoji="🛡",description="Apply for Moderator"),
            discord.SelectOption(label="Support",emoji="🛠",description="Apply for Support")
        ]
        super().__init__(placeholder="Choose a staff role...",options=options)
    async def callback(self, interaction):
        user, guild = interaction.user, interaction.guild
        role_requested=self.values[0]
        category=guild.get_channel(TICKET_CATEGORY_ID)
        if not category:
            await interaction.response.send_message("❌ Ticket category not found.",ephemeral=True); return
        overwrites={guild.default_role: discord.PermissionOverwrite(view_channel=False),
                    user: discord.PermissionOverwrite(view_channel=True,send_messages=True)}
        for role in guild.roles:
            if role.id in ADMIN_ROLE_IDS: overwrites[role]=discord.PermissionOverwrite(view_channel=True,send_messages=True)
        channel = await guild.create_text_channel(name=f"application-{user.name}",category=category,overwrites=overwrites)
        view=ApplicationButtons(user,role_requested)
        await channel.send(f"📝 **Staff Application**\nUser: {user.mention}\nRequested Role: **{role_requested}**\nAdmins, review below:",view=view)
        await interaction.response.send_message(f"✅ Application for **{role_requested}** created: {channel.mention}",ephemeral=True)

class ApplicationPanel(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(ApplicationDropdown())

class ApplicationButtons(View):
    def __init__(self, applicant, role_requested):
        super().__init__(timeout=None)
        self.applicant=applicant
        self.role_requested=role_requested
    @discord.ui.button(label="Approve", style=discord.ButtonStyle.success, emoji="✅")
    async def approve(self, interaction, button):
        if not is_admin(interaction.user):
            await interaction.response.send_message("❌ No permission.",ephemeral=True); return
        await interaction.response.send_message(f"✅ Application approved for {self.applicant.mention}",ephemeral=False)
    @discord.ui.button(label="Deny", style=discord.ButtonStyle.danger, emoji="❌")
    async def deny(self, interaction, button):
        if not is_admin(interaction.user):
            await interaction.response.send_message("❌ No permission.",ephemeral=True); return
        await interaction.response.send_message(f"❌ Application denied for {self.applicant.mention}",ephemeral=False)
    @discord.ui.button(label="Close", style=discord.ButtonStyle.secondary, emoji="🔒")
    async def close(self, interaction, button):
        if not is_admin(interaction.user):
            await interaction.response.send_message("❌ No permission.",ephemeral=True); return
        log_channel = interaction.guild.get_channel(LOG_CHANNEL_ID)
        if log_channel:
            await log_channel.send(f"📁 Staff Application closed: {interaction.channel.name}")
        await interaction.channel.delete(reason="Staff application closed")

@bot.command()
@commands.has_permissions(administrator=True)
async def staffpanel(ctx):
    embed=discord.Embed(title="💎 NV | Staff Applications",description="Select role to apply 👇",color=discord.Color.purple())
    await ctx.send(embed=embed,view=ApplicationPanel())

# ----------------------------- OPENING GIVEAWAY -----------------------------
class GiveawayView(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.winner_chosen = False

    @discord.ui.button(label="🎉 Participate", style=discord.ButtonStyle.success, emoji="🎉")
    async def participate(self, interaction: discord.Interaction, button: Button):
        if self.winner_chosen:
            await interaction.response.send_message("❌ Ο νικητής έχει ήδη ανακοινωθεί!", ephemeral=True)
            return

        self.winner_chosen = True
        winner = interaction.user
        await interaction.response.send_message(
            f"🎉 Congrats {winner.mention}! You've won! Please create your ticket to get your rewards!"
        )

        guild = interaction.guild
        category = guild.get_channel(TICKET_CATEGORY_ID)
        overwrites = {guild.default_role: discord.PermissionOverwrite(view_channel=False),
                      winner: discord.PermissionOverwrite(view_channel=True, send_messages=True)}
        for role_id in ADMIN_ROLE_IDS:
            role = guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True)

        ticket_channel = await guild.create_text_channel(
            name=f"ticket-{winner.name}",
            category=category,
            overwrites=overwrites
        )
        await ticket_channel.send(
            f"🎫 {winner.mention} welcome! Please claim your rewards here."
        )

@bot.command()
@commands.has_permissions(administrator=True)
async def opening(ctx):
    embed = discord.Embed(
        title="🎁 Opening Giveaway",
        description=(
            "Με το επίσημο άνοιγμα του Discord server μας, προσφέρουμε:\n"
            "🏆 Custom Discord Bot για 3 μήνες\n\n"
            "🕛 Έναρξη: σήμερα στις 12:00\n"
            "👤 Νικητής: 1\n\n"
            "Το bot περιλαμβάνει:\n"
            "• Custom commands\n"
            "• Moderation & automations\n"
            "• Υποστήριξη & ρυθμίσεις\n\n"
            "Συμμετοχή:\n"
            "• Join στον server\n"
            "• React 🎉 στο event \n"
            "• Μείνε στο server μέχρι τη λήξη\n\n"
            "📢 Ο νικητής θα ανακοινωθεί δημόσια."
        ),
        color=discord.Color.blue()
    )
    view = GiveawayView()
    await ctx.send(embed=embed, view=view)


# ----------------------------- LOG CHANNELS -----------------------------
MESSAGE_LOG_CHANNEL = 1453395299602006167
ROLE_LOG_CHANNEL = 1453395252550439034
JOIN_LEAVE_LOG_CHANNEL = 1453395355176669289

# ----------------------------- MESSAGE LOGS -----------------------------
@bot.event
async def on_message_delete(message):
    if message.author.bot: return
    channel = bot.get_channel(MESSAGE_LOG_CHANNEL)
    await channel.send(f"🗑️ **Message deleted** in {message.channel.mention} by {message.author.mention}: {message.content}")

@bot.event
async def on_message_edit(before, after):
    if before.author.bot: return
    channel = bot.get_channel(MESSAGE_LOG_CHANNEL)
    await channel.send(f"✏️ **Message edited** in {before.channel.mention} by {before.author.mention}:\nBefore: {before.content}\nAfter: {after.content}")

# ----------------------------- ROLE LOGS -----------------------------
@bot.event
async def on_member_update(before, after):
    if before.roles != after.roles:
        channel = bot.get_channel(ROLE_LOG_CHANNEL)
        added = [r.mention for r in after.roles if r not in before.roles]
        removed = [r.mention for r in before.roles if r not in after.roles]
        if added:
            await channel.send(f"✅ **Role added** to {after.mention}: {', '.join(added)}")
        if removed:
            await channel.send(f"❌ **Role removed** from {after.mention}: {', '.join(removed)}")

# ----------------------------- JOIN / LEAVE LOGS -----------------------------
@bot.event
async def on_member_join(member):
    channel = bot.get_channel(JOIN_LEAVE_LOG_CHANNEL)
    await channel.send(f"👋 {member.mention} joined the server.")

@bot.event
async def on_member_remove(member):
    channel = bot.get_channel(JOIN_LEAVE_LOG_CHANNEL)
    await channel.send(f"👋 {member.mention} left the server.")









from discord.ui import View, Select, Button
import discord
import asyncio

# ----------------- CONFIG -----------------
TICKET_CATEGORY_ID = 1430592456251932703
ADMIN_ROLE_IDS = [
    1430598482376523978,
    1430597627447214221,
    1447222289438343239,
    1430597077552988243
]
LOG_CHANNEL_ID = 1454467611105431562

# ----------------- Buttons -----------------
class ApplicationButtons(View):
    def __init__(self, applicant):
        super().__init__(timeout=None)
        self.applicant = applicant

    @discord.ui.button(label="Accept", style=discord.ButtonStyle.success, emoji="✅")
    async def accept(self, interaction: discord.Interaction, button: Button):
        if not any(role.id in ADMIN_ROLE_IDS for role in interaction.user.roles):
            await interaction.response.send_message("❌ Δεν έχεις άδεια.", ephemeral=True)
            return
        await interaction.response.send_message(f"✅ Application approved for {self.applicant.mention}", ephemeral=False)

    @discord.ui.button(label="Deny", style=discord.ButtonStyle.danger, emoji="❌")
    async def deny(self, interaction: discord.Interaction, button: Button):
        if not any(role.id in ADMIN_ROLE_IDS for role in interaction.user.roles):
            await interaction.response.send_message("❌ Δεν έχεις άδεια.", ephemeral=True)
            return
        await interaction.response.send_message(f"❌ Application denied for {self.applicant.mention}", ephemeral=False)

    @discord.ui.button(label="Close", style=discord.ButtonStyle.secondary, emoji="🔒")
    async def close(self, interaction: discord.Interaction, button: Button):
        if not any(role.id in ADMIN_ROLE_IDS for role in interaction.user.roles):
            await interaction.response.send_message("❌ Δεν έχεις άδεια.", ephemeral=True)
            return
        log_channel = interaction.guild.get_channel(LOG_CHANNEL_ID)
        if log_channel:
            await log_channel.send(f"📁 Application ticket closed: {interaction.channel.name}")
        await interaction.channel.delete(reason="Application closed")

# ----------------- Dropdown -----------------
class ApplicationDropdown(Select):
    def __init__(self):
        options = [
            discord.SelectOption(
                label="Apply for Management",
                description="Κάνε apply για θέση management.",
                emoji="👑"
            ),
            discord.SelectOption(
                label="Support Team",
                description="Γίνε μέλος της ομάδας υποστήριξης.",
                emoji="🛠"
            ),
            discord.SelectOption(
                label="Partner",
                description="Κάνε αίτηση για συνεργασία.",
                emoji="🤝"
            ),
            discord.SelectOption(
                label="Designer Team",
                description="Γίνε μέλος της ομάδας σχεδιαστών.",
                emoji="🎨"
            ),
        ]
        super().__init__(placeholder="Διάλεξε το role που θέλεις να κάνεις apply...", options=options)

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        user = interaction.user
        category = guild.get_channel(TICKET_CATEGORY_ID)
        if not category:
            await interaction.response.send_message("❌ Η κατηγορία tickets δεν βρέθηκε.", ephemeral=True)
            return

        # Δημιουργούμε private channel
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True)
        }
        for role_id in ADMIN_ROLE_IDS:
            role = guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True)

        channel = await guild.create_text_channel(
            name=f"application-{user.name}",
            category=category,
            overwrites=overwrites
        )

        # Πολλαπλές ερωτήσεις ανάλογα με επιλογή
        questions = {
            "Apply for Management": [
                "Γράψε γιατί θέλεις να γίνεις Management:",
                "Ποιες είναι οι εμπειρίες σου στο management?",
                "Τι θα προσφέρεις στην ομάδα;"
            ],
            "Support Team": [
                "Γράψε γιατί θέλεις να γίνεις Support Team:",
                "Ποιες γλώσσες ή εργαλεία γνωρίζεις για υποστήριξη;",
            ],
            "Partner": [
                "Γράψε γιατί θέλεις να γίνεις Partner:",
                "Ποιες συνεργασίες έχεις κάνει μέχρι τώρα;",
            ],
            "Designer Team": [
                "Γράψε γιατί θέλεις να γίνεις Designer Team:",
                "Ποια είναι η εμπειρία σου στο design;",
                "Στείλε links με προηγούμενες δουλειές σου:"
            ]
        }

        selected_questions = questions.get(self.values[0], ["Στείλε τα στοιχεία σου:"])

        # Embed με GIF και τις ερωτήσεις
        embed = discord.Embed(
            title=f"{self.values[0]} Application",
            description=f"{user.mention}, απάντησε στις παρακάτω ερωτήσεις:\n" + "\n".join(selected_questions),
            color=discord.Color.purple()
        )
        embed.set_image(url="attachment://yourgif.gif")
        file = discord.File("C:/Users/Barrett/Downloads/gif.gif", filename="yourgif.gif")
        await channel.send(embed=embed, file=file, view=ApplicationButtons(user))

        await interaction.response.send_message(f"✅ Private channel δημιουργήθηκε: {channel.mention}", ephemeral=True)

# ----------------- View -----------------
class ApplicationPanel(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(ApplicationDropdown())

# ----------------- Command -----------------
@bot.command()
async def staffapply(ctx):
    embed = discord.Embed(
        title="💎 Staff Applications",
        description="Διάλεξε το role που θέλεις να κάνεις apply:",
        color=discord.Color.blue()
    )
    embed.set_image(url="attachment://yourgif.gif")  # Το GIF εμφανίζεται και πριν τις επιλογές
    file = discord.File("C:/Users/Barrett/Downloads/gif.gif", filename="yourgif.gif")
    await ctx.send(embed=embed, file=file, view=ApplicationPanel())

#------security panel------------


class PanelButtons(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Purchase",
        style=discord.ButtonStyle.success,
        emoji="🛒",
        custom_id="panel_purchase"
    )
    async def purchase(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "🛒 Για αγορά, άνοιξε ticket ή επικοινώνησε με admin.",
            ephemeral=True
        )

    @discord.ui.button(
        label="Questions",
        style=discord.ButtonStyle.primary,
        emoji="❓",
        custom_id="panel_questions"
    )
    async def questions(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "❓ Για ερωτήσεις, στείλε DM σε admin ή άνοιξε ticket.",
            ephemeral=True
        )
@bot.event
async def on_ready():
    # ===== SECURITY PANEL =====
    bot.add_view(PanelButtons())      # security panel buttons

    # ===== TICKET SYSTEM =====
    bot.add_view(TicketPanel())       # dropdown panel
    bot.add_view(CloseTicket())       # close ticket button

    print(f"✅ Logged in as {bot.user}")
    print("🛡️ Security panel ready")
    print("🎟️ Ticket system ready (persistent)")




@bot.command()
@commands.has_permissions(administrator=True)
async def panel(ctx):
    price_emoji = "<:NV_Price:1454979286141243454>"

    embed = discord.Embed(
        title="🛡️ **NV SECURITY SYSTEM**",
        description=(
            "**🔐 SYSTEM STATUS OVERVIEW**\n\n"
            "🟢 **GLOBAL SECURITY:** `ENABLED`\n"
            "🟢 **ANTI-LINK PROTECTION:** `ACTIVE`\n"
            "🟢 **ANTI-NUKE SYSTEM:** `ARMED`\n\n"
            "👑 **ACCESS LEVEL:** `ADMINISTRATORS ONLY`\n"
            "🛡️ **PROTECTION TIER:** `PREMIUM • AUTOMATIC • REAL-TIME`\n\n"
            "**💰 PRICING PLANS**\n"
            f"{price_emoji} **4€**  → **1 MONTH**\n"
            f"{price_emoji} **10€** → **3 MONTHS**\n"
            f"{price_emoji} **18€** → **6 MONTHS**\n"
            f"{price_emoji} **30€** → **12 MONTHS**\n\n"
            "**💳 PAYMENT METHODS**\n"
            "💰 **PayPal** • 💳 **Revolut** • 🪙 **Crypto**"
        ),
        color=discord.Color.dark_blue()
    )

    embed.set_image(url="https://cdn.discordapp.com/attachments/1452708901458939977/1454978856791572564/content.png")

    await ctx.send(embed=embed, view=PanelButtons())



@bot.event
async def on_member_join(member):
    # Βρες το κανάλι "welcome" ή άλλαξε το σε κάποιο άλλο
    channel = discord.utils.get(member.guild.text_channels, name='🚀arrivals')
    if channel:
        await channel.send(f'Γεια σου {member.mention}, καλωσόρισες στον server μας!')







# ----------------------------- RUN -----------------------------
webserver.keep_alive
bot.run(TOKEN)