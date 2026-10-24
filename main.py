import asyncio.subprocess
import collections
import datetime
import glob
import http.cookiejar
import logging
import os
import shutil
import subprocess
import time
import traceback
import typing
import uuid
from http.cookiejar import MozillaCookieJar
from io import BytesIO
from typing import Literal
import demoji
import aiohttp
import discord
import fish_audio_sdk
import fishaudio.core
import gallery_dl
import github
import gtts
import pymysql
import requests
import yt_dlp
from aiohttp.abc import AbstractCookieJar
from dbutils.pooled_db import PooledDB
from discord import app_commands, ClientException
from discord.app_commands import guilds
from discord.ext import commands
from discord.ext.commands import Context
from dotenv import load_dotenv
from fish_audio_sdk import TTSRequest
from fishaudio import FishAudio, APIError
import fishaudio
from fishaudio.types import Voice
from gtts import gTTS
import instaloader
from instaloader import Post, RateController

#from fishaudio.utils import save


load_dotenv()

fishttsclient = FishAudio(api_key=os.getenv("fish_key"))


timeout = 10

intents = discord.Intents.default()


intents.voice_states = True
intents.messages = True
intents.message_content = True
bot = commands.Bot(command_prefix="d!",intents=intents)


github_auth = github.Auth.Token(os.getenv("github_secret"))
githubInstance = github.Github(auth=github_auth)
botGithub = githubInstance.get_repo("tamim999ksa/goat-bot")

instaclient = instaloader.Instaloader(max_connection_attempts=1,filename_pattern="{target}",download_video_thumbnails=False)

instaclient.load_session_from_file(filename=os.path.abspath(os.path.curdir+"/insta_session"),username="familyfriendlydagoat")


ttsqueue = {'guilds': {}}

currentversion = botGithub.get_commits()[0].commit.sha

dbpool = PooledDB(
    creator=pymysql,
    maxconnections=5,
    ping=1,
    host=os.getenv("db_host"),
    password=os.getenv("db_pass"),
    user=os.getenv('db_user'),
    port=18940,
    database="defaultdb",
    autocommit=True
)
#print(list)

class ChangePageButton(discord.ui.Button):
    def __init__(self, label: str, action_type: str):
        super().__init__(
            label=label,
            style=discord.ButtonStyle.primary
        )
        self.action_type = action_type

    async def callback(self, interaction: discord.Interaction):
        view: PageView = self.view

        if self.action_type == "next":
            view.page += 1
        else:
            view.page -= 1

        await view.update_message(interaction)


class PageView(discord.ui.View):
    def __init__(self, modellist: list):
        super().__init__()
        self.modellist = modellist
        self.page = 0

        self.prev_button = ChangePageButton(label="⬅️", action_type="previous")
        self.next_button = ChangePageButton(label="➡️", action_type="next")

        self.add_item(self.prev_button)
        self.add_item(self.next_button)

        self.update_buttons()

    def update_buttons(self):
        self.prev_button.disabled = self.page == 0
        self.next_button.disabled = self.page == len(self.modellist) - 1

    def build_embed(self) -> discord.Embed:
        currentmodel: Voice = self.modellist[self.page]
        embed = discord.Embed(
            title="Search results",
            description=currentmodel.title,
            color=discord.Color.green()
        )
        embed.set_thumbnail(
            url=f"https://public-platform.r2.fish.audio/cdn-cgi/image/width=128,format=png/{currentmodel.cover_image}")
        embed.add_field(name="id", value=currentmodel.id)
        embed.add_field(name="likes", value=currentmodel.like_count)
        embed.set_footer(text=f"Page {self.page + 1} of {len(self.modellist)}")
        return embed

    async def update_message(self, interaction: discord.Interaction):
        self.update_buttons()
        embed = self.build_embed()
        await interaction.response.edit_message(embed=embed, view=self)


@bot.event
async def on_guild_join(guild: discord.Guild):
    if guild.id not in ttsqueue['guilds']:
        ttsqueue['guilds'].update({f'{guild.id}': collections.deque()})
@bot.event
async def on_guild_leave(guild: discord.Guild):
    if guild.id in ttsqueue['guilds']:
        ttsqueue['guilds'].pop(guild.id)

@bot.tree.command(name="banuser")
async def banuser(interaction: discord.Interaction,user:str):
    if interaction.user.id != 756504591725756537:
        return
    ttsdb = None
    ttscursor = None
    try:
        ttsdb = dbpool.connection()
        ttscursor = ttsdb.cursor()
        ttscursor.execute(f"""CREATE TABLE IF NOT EXISTS BANNED_USERS(
                                                    ID BIGINT PRIMARY KEY NOT NULL
                                                    );""")
        ttscursor.execute("INSERT INTO BANNED_USERS VALUES (%s)", int(user))
    except Exception as e:
        traceback.print_exc()
    finally:
        if ttscursor:
            ttscursor.close()
        if ttsdb:
            ttsdb.close()

@bot.tree.command(name="unbanuser")
async def unbanuser(interaction: discord.Interaction,user:str):
    if interaction.user.id != 756504591725756537:
        return
    ttsdb = None
    ttscursor = None
    try:
        ttsdb = dbpool.connection()
        ttscursor = ttsdb.cursor()
        ttscursor.execute("DELETE FROM BANNED_USERS WHERE ID=(%s)", int(user))
    except Exception as e:
        traceback.print_exc()
    finally:
        if ttscursor:
            ttscursor.close()
        if ttsdb:
            ttsdb.close()



@bot.tree.command(name="searchmodel")
async def searchmodel(interaction: discord.Interaction, search: str):
    try:
        mlist = fishttsclient.voices.list(title=search, page_size=10).items

        modellist = list(mlist)

        if not modellist:
            await interaction.response.send_message("No models found matching that search.", ephemeral=True)
            return

        view = PageView(modellist)

        embed = view.build_embed()

        await interaction.response.send_message(embed=embed, ephemeral=True, view=view)

    except Exception as e:
        traceback.print_exc()
        print(e)
        if not interaction.response.is_done():
            await interaction.response.send_message("An error occurred while fetching models.", ephemeral=True)


def server_request(server_id: str = "26d0069e-84b7-4408-90fb-432652b9a90b", optype: str="resources"):
    return requests.get(
        f"https://control.sparkedhost.us/api/client/servers/{server_id}/{optype}",
        headers={
            "Authorization": f"Bearer {os.getenv('pkey')}"
        }
    )

@bot.event
async def on_ready():
    print("bot awake")
    for guild in bot.guilds:
        try:
            print(guild.id)
            ttsqueue['guilds'].update({f'{guild.id}': collections.deque()})
        except Exception as e:
            print(e)
            traceback.print_exc()
    print(ttsqueue)
    try:
        await bot.tree.sync()
        print("synced commands")
    except Exception as e:
        print(f"failed to sync commands: {e}")

@bot.command()
async def hellobro(ctx):
    await ctx.send("hello")


@bot.command()
async def serverstatus(interaction: discord.Interaction):
    statuscolor = None
    plrs = server_request(optype="players").json()
    plrcount = len(plrs.get('players'))
    players = ""
    for i in plrs.get('players'):
        players +=i.get('name')+"\n"
    check = server_request(optype="resources")
    status = check.json()
    if status.get('attributes').get('current_state') == "starting":
        statuscolor = discord.Color.orange()
    elif status.get('attributes').get('current_state') == "offline":
        statuscolor = discord.Color.red()
    elif status.get('attributes').get('current_state') == "running":
        statuscolor = discord.Color.green()
    embed = discord.Embed(
        title="Server status",
        color=statuscolor,
        description=f"""Server is currently {status.get('attributes').get('current_state')}.
                        Players: {plrcount}
                        {players}"""
    )
    await interaction.response.send_message(embed=embed)


@bot.event
async def on_voice_state_update(member:discord.Member, before:discord.VoiceState, after:discord.VoiceState):
    if len(before.channel.members) == 1:
        print("no members left")
        await bot.get_guild(member.guild.id).voice_client.disconnect(force=True)


@bot.tree.command(name="currentid")
async def cmd(interaction: discord.Interaction,id:str=None):
    if id is None: id = interaction.user.id
    ttsdb = None
    ttscursor = None
    try:
        ttsdb = dbpool.connection()
        ttscursor = ttsdb.cursor()
        ttscursor.execute(f"SELECT MODELID FROM TTS_{interaction.guild.id} WHERE ID=%s", int(id))
        modelid = ttscursor.fetchone()
        await interaction.response.send_message(f"Current modelid: {modelid[0]}")

    except Exception as e:
        traceback.print_exc()
    finally:
        if ttscursor:
            ttscursor.close()
        if ttsdb:
            ttsdb.close()


@bot.command()
async def startserver(interaction: discord.Interaction):
    check = server_request("resources")
    status = check.json()
    if status.get('attributes').get('current_state') == "starting":
        await interaction.response.send_message("Server is currently starting. Please wait.")
    elif status.get('attributes').get('current_state') == "offline":
        await interaction.response.send_message("Starting server...")
        request = requests.post(
            "https://control.sparkedhost.us/api/client/servers/26d0069e-84b7-4408-90fb-432652b9a90b/power",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {os.getenv('pkey')}"
            },
            json={
                "signal": "start"
            }
        )
        print(request.status_code)
        if request.status_code == 204:
            await interaction.response.send_message("Starting server...")
        else:
            await interaction.response.send_message("An error occurred.")
    elif status.get('attributes').get('current_state') == "running":
        await interaction.response.send_message("Server is already on.")

@bot.tree.command()
@app_commands.user_install()
@app_commands.allowed_installs(guilds=False, users=True)
@app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)
async def download(interaction: discord.Interaction,link:str):
            await interaction.response.send_message("Downloading...")
            if not link.startswith("https://www.instagram"):
                try:

                    vn = uuid.uuid4()
                    yt_opts = {
                               # 'cookiesfrombrowser': ('firefox', None, None, None),
                        	   # 'cookiefile': fr'{os.path.abspath(os.path.curdir)}/cookies.txt',
                        		'format_sort': ['vcodec:h264'],
                                'merge_output_format': 'mp4',
                                'extractor_args': {'youtube': {'player_client': ['default', 'web_embedded']}},
                                'http_headers': {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                                'AppleWebKit/537.36 (KHTML, like Gecko)'
                                'Chrome/120.0.0.0 Safari/537.36'},
                                'outtmpl': {'default': fr'{os.path.abspath(os.path.curdir)}/{vn}.%(ext)s'}
                               }
                    ytd = yt_dlp.YoutubeDL(params=yt_opts)
                    ytd.download(link)

                    videofile = discord.File(fr"{os.path.abspath(os.path.curdir)}/{vn}.mp4")

                    await interaction.edit_original_response(content=f"Sent by <@{interaction.user.id}>:", attachments=[videofile])
                    os.remove(fr"{os.path.abspath(os.path.curdir)}/{vn}.mp4")
                except:
                    try:
                        vn = uuid.uuid4()
                        #prc = await asyncio.subprocess.create_subprocess_exec(*['gallery-dl.exe', '-f' f'{vn}.jpg', '-D', fr'C:\Users\tamim\PycharmProjects\didybot', f'{msg.content}'])
                        gallery_dl.config.set(("extractor",), "filename", f"{vn}"".{extension}")
                        #gallery_dl.config.set(["extractor", ], "cookies", f"{os.path.abspath(os.path.curdir)}/cookies.txt")
                        gallery_dl.config.set(("extractor",), "directory", "")
                        gallery_dl.config.set(("extractor",), "base-directory", "")
                        gallery_dl.config.set(("extractor", "tiktok"),  "audio",  False)
                        gallery_dl.config.set(("extractor",), "user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
                        imgdownload = gallery_dl.job.DownloadJob(link).run()

                        photo = discord.File(fr"{os.path.abspath(os.path.curdir)}/{vn}.jpg")
                        await interaction.edit_original_response(content=f"Sent by <@{interaction.user.id}>:", attachments=[photo])
                        os.remove(fr"{os.path.abspath(os.path.curdir)}/{vn}.jpg")
                    except Exception as e:
                        await interaction.message.channel.send(f"<@{interaction.message.author.id}> An error occurred while trying to download video/image.\n Error: {e}")
            if link.startswith("https://www.instagram"):
                print(link)
                vn = uuid.uuid4()
                post_id = link.split("/")[4]
                post = Post.from_shortcode(instaclient.context, shortcode=post_id)
                dl_req = instaclient.download_post(target=str(vn), post=post)
                if dl_req:
                    if post.is_video:
                        await interaction.edit_original_response(content=f"Sent by <@{interaction.user.id}>:",
                                               attachments=[discord.File(os.path.abspath(os.path.curdir + fr"/{vn}/{vn}.mp4"))])
                    else:
                        image_files=glob.glob(os.path.abspath(os.path.curdir+fr"/{vn}/*.webp"),recursive=True) + \
                                    glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.jpg"),recursive=True) + \
                                    glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.png"),recursive=True) + \
                                    glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.mp4"), recursive=True) + \
                                    glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.webm"), recursive=True)
                        print(image_files)
                        if "img_index=" in link:
                            try:
                                print(int(link[link.find("img_index=")+10]))
                                await interaction.edit_original_response(content=f"Sent by <@{interaction.user.id}>:",attachments=[discord.File(sorted(image_files)[int(link[link.find("img_index=")+10])])])
                            except Exception as e:
                                traceback.print_exc()
                                print(e)
                        else:
                            await interaction.edit_original_response(content=f"Sent by <@{interaction.user.id}>:",attachments=[discord.File(image_files[0])])
                else:
                    await interaction.message.channel.send("Error downloading post.")
                if os.path.exists(os.path.abspath(os.path.curdir+f"/{vn}")):
                    shutil.rmtree(os.path.abspath(os.path.curdir+f"/{vn}"))

gallery_dl.config.load(f"{os.path.abspath(os.path.curdir)}/gdConfig.json")
@bot.event
async def on_message(msg: discord.Message):
    if msg.author.id != bot.user.id or not msg.author.bot or msg.author.id == 974297735559806986:
        if bot.user in msg.mentions and msg.content == f"<@{bot.user.id}>":
            await msg.channel.send("https://cdn.discordapp.com/attachments/1487906189655277570/1531896773013143663/e946d224-d9e2-4b7c-b2e0-0b5dc44648e61.gif?ex=6a6ae18b&is=6a69900b&hm=e177666dc4a936b8afc410a47982f1c57ed64185c569bffc64b1c935127d9c1b&")
        if msg.content.startswith("https://www.tiktok") or msg.content.startswith("https://www.youtube.com/shorts"):
            if msg.content.startswith("https://"):
                try:
                    vn = uuid.uuid4()
                    yt_opts = {
                               # 'cookiesfrombrowser': ('firefox', None, None, None),
                        	   # 'cookiefile': fr'{os.path.abspath(os.path.curdir)}/cookies.txt',
                        		'format_sort': ['vcodec:h264'],
                                'merge_output_format': 'mp4',
                                'extractor_args': {'youtube': {'player_client': ['default', 'web_embedded']}},
                                'http_headers': {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                                'AppleWebKit/537.36 (KHTML, like Gecko)'
                                'Chrome/120.0.0.0 Safari/537.36'},
                                'outtmpl': {'default': fr'{os.path.abspath(os.path.curdir)}/{vn}.%(ext)s'}
                               }
                    ytd = yt_dlp.YoutubeDL(params=yt_opts)
                    ytd.download(msg.content)
                    await msg.delete()
                    videofile = discord.File(fr"{os.path.abspath(os.path.curdir)}/{vn}.mp4")
                    await msg.channel.send(f"Sent by <@{msg.author.id}>:", file=videofile)
                    os.remove(fr"{os.path.abspath(os.path.curdir)}/{vn}.mp4")
                except:
                    try:
                        vn = uuid.uuid4()
                        #prc = await asyncio.subprocess.create_subprocess_exec(*['gallery-dl.exe', '-f' f'{vn}.jpg', '-D', fr'C:\Users\tamim\PycharmProjects\didybot', f'{msg.content}'])
                        gallery_dl.config.set(("extractor",), "filename", f"{vn}"".{extension}")
                        #gallery_dl.config.set(["extractor", ], "cookies", f"{os.path.abspath(os.path.curdir)}/cookies.txt")
                        gallery_dl.config.set(("extractor",), "directory", "")
                        gallery_dl.config.set(("extractor",), "base-directory", "")
                        gallery_dl.config.set(("extractor", "tiktok"),  "audio",  False)
                        gallery_dl.config.set(("extractor",), "user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
                        imgdownload = gallery_dl.job.DownloadJob(msg.content).run()
                        await msg.delete()
                        photo = discord.File(fr"{os.path.abspath(os.path.curdir)}/{vn}.jpg")
                        await msg.channel.send(f"Sent by <@{msg.author.id}>:", file=photo)
                        os.remove(fr"{os.path.abspath(os.path.curdir)}/{vn}.jpg")
                    except Exception as e:
                        await msg.channel.send(f"<@{msg.author.id}> An error occurred while trying to download video/image.\n Error: {e}")
        if msg.content.startswith("https://www.instagram"):
            print(msg.content)
            vn = uuid.uuid4()
            post_id = msg.content.split("/")[4]
            post = Post.from_shortcode(instaclient.context, shortcode=post_id)
            dl_req = instaclient.download_post(target=str(vn), post=post)
            if dl_req:
                if post.is_video:
                    await msg.channel.send(f"Sent by <@{msg.author.id}>:", file=discord.File(os.path.abspath(os.path.curdir + fr"/{vn}/{vn}.mp4")))
                else:
                    image_files = glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.webp"),
                                            recursive=True) + \
                                  glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.jpg"),
                                            recursive=True) + \
                                  glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.png"),
                                            recursive=True) + \
                                  glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.mp4"),
                                            recursive=True) + \
                                  glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.webm"),
                                            recursive=True)
                    print(image_files)
                    if "img_index=" in msg.content:
                        try:
                            print(int(msg.content[msg.content.find("img_index=") + 10]))
                            await msg.channel.send(f"Sent by <@{msg.author.id}>:", file=discord.File(sorted(image_files)[int(msg.content[msg.content.find("img_index=") + 10])]))
                        except Exception as e:
                            traceback.print_exc()
                            print(e)
                    else:
                        await msg.channel.send(content=f"Sent by <@{msg.author.id}>:",file=discord.File(image_files[0]))
            else:
                await msg.channel.send("Error downloading post.")
            if os.path.exists(os.path.abspath(os.path.curdir + f"/{vn}")):
                shutil.rmtree(os.path.abspath(os.path.curdir + f"/{vn}"))
    #if msg.content.startswith("https://www.instagram"):
    #    vn = uuid.uuid4()
    #    post_id = msg.content.split("/")[4]
    #    post = Post.from_shortcode(instaclient.context, shortcode=post_id)
    #    dl_req = instaclient.download_post(target=str(vn), post=post)
    #    if dl_req:
    #        if post.is_video:
    #            await msg.channel.send(f"Sent by <@{msg.author.id}>:",
    #                                   file=discord.File(os.path.abspath(os.path.curdir + fr"/{vn}/{vn}.mp4")))
    #        else:
    #            image_files=glob.glob(os.path.abspath(os.path.curdir+fr"/{vn}/*.webp"),recursive=True) + \
    #                        glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.jpg"),recursive=True) + \
    #                        glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.png"),recursive=True) + \
    #                        glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.mp4"), recursive=True) + \
    #                        glob.glob(os.path.abspath(os.path.curdir + fr"/{vn}/*.webm"), recursive=True)
    #            print(image_files)
    #            if "img_index=" in msg.content:
    #                try:
    #                    print(msg.content.find("img_index=")+1)
    #                    await msg.channel.send(f"Sent by <@{msg.author.id}>:",file=discord.File(sorted(image_files)[int(msg.content[msg.content.find("img_index=")+10])-1]))
    #                except Exception as e:
    #                    traceback.print_exc()
    #                    print(e)
    #            else:
    #                await msg.channel.send(f"Sent by <@{msg.author.id}>:",file=discord.File(image_files[0]))
    #    else:
    #        await msg.channel.send("Error downloading post.")
    #    if os.path.exists(os.path.abspath(os.path.curdir+f"/{vn}")):
    #        shutil.rmtree(os.path.abspath(os.path.curdir+f"/{vn}"))

    if msg.content.startswith("tts"):
        try:
            ctx = await bot.get_context(msg)
            ctx.command = bot.get_command("tts")
            ctx.view.skip_string("tts")
            ctx.args = [ctx.command.cog, ctx] if ctx.command.cog else [ctx]
            await bot.invoke(ctx)
        except Exception as e:
            traceback.print_exc()
            print(e)
    await bot.process_commands(msg)


#@bot.slash_command()
#async def roll(ctx):
#    characterdb = sqlite3.connect("characters.db")
#    cursor = characterdb.cursor()
#
#    comand = cursor.execute(f"select name from characters where randomvalue ={random.randint(1,2)}").fetchall()
#    print(comand)


@bot.command()
async def say(ctx, *, msg):
    if ctx.author.id == 756504591725756537:
        await bot.get_guild(923620715457048596).get_channel(1065695066821247027).send(msg)

async def checkForUpdate():
    while True:
        await asyncio.sleep(5)
        if currentversion != botGithub.get_commits()[0].commit.sha:
            embed = discord.Embed(
                title="BOT UPDATE",
                description=f"`{currentversion[:7]}` -> `{botGithub.get_commits()[0].commit.sha[:7]}`\n\nCommit Text: {botGithub.get_commits()[0].commit.message}\n \n Bot will shut down now and turn back on in a few seconds...",
                color=discord.Color.green()
            )
            await bot.get_guild(923620715457048596).get_channel(1065695066821247027).send(embed=embed)
            await bot.close()
            break


@bot.command()
async def testembed(ctx):
    embed = discord.Embed(
        title="BOT UPDATE",
        description=f"`{currentversion[:7]}` -> `{botGithub.get_commits()[0].commit.sha[:7]}`\n\nCommit Text: {botGithub.get_commits()[0].commit.message}\n \n Bot will shut down now and turn back on in a few seconds...",
        color=discord.Color.green()
    )
    await ctx.send(embed=embed)

@bot.command()
async def play(ctx, filename: str = "audio.mp3"):
    # 1. Verify the user is in a voice channel
    if not ctx.author.voice:
        return await ctx.send("You must be in a voice channel to use this command!")

    voice_channel = ctx.author.voice.channel

    # 2. Connect to the voice channel
    if ctx.voice_client is None:
        vc = await voice_channel.connect()
    else:
        vc = ctx.voice_client

    # 3. Stop any audio that is currently playing
    if vc.is_playing():
        vc.stop()

    # 4. Play the audio file
    try:
        # If ffmpeg is not in PATH, pass the executable path directly:
        # source = discord.FFmpegPCMAudio("audio.mp3", executable="C:/path/to/ffmpeg.exe")
        source = discord.FFmpegPCMAudio(filename,executable=r"C:\Users\tamim\PycharmProjects\didybot\ffmpeg.exe")

        vc.play(source, after=lambda e: print(f"Finished playing: {e}" if e else "Finished playing."))
        await ctx.send(f"Now playing: {filename}")

    except Exception as e:
        print(e)


@bot.command()
async def ttstest(ctx, model, *, msg):
    try:
        if ctx.voice_client is None and ctx.author.id != 974297735559806986:
            vc = await ctx.author.voice.channel.connect()
        elif ctx.author.id == 974297735559806986:
            vc = bot.get_guild(923620715457048596).voice_client
        else:
            vc = ctx.voice_client

        header = {
            "text": f"{msg}",
            "language": None,
            "chunk_length": 100,  # Smaller chunk size
            "format": "wav",
            "references": [{"audio": "string", "text": "string"}],
            "reference_id": f"{model}",
            "seed": None,
            "use_memory_cache": "on",  # Keep memory cache enabled
            "normalize": True,
            "normalization_options": {
                "normalize": True,
                "unit_normalization": False,
                "url_normalization": False,
                "email_normalization": False,
                "optional_pluralization_normalization": False,
                "phone_normalization": False,
                "replace_remaining_symbols": False
            },
            "streaming": False,
            "max_new_tokens": 300,  # Reduced from 1024
            "top_p": 0.8,
            "repetition_penalty": 1.1,
            "temperature": 0.7
        }

        # Use aiohttp to prevent the bot from freezing during generation
        async with aiohttp.ClientSession() as session:
            async with session.post("http://127.0.0.1:8880/v1/tts", json=header) as response:
                if response.status != 200:
                    print(f"API Error: {response.status}")
                    return

                audio_data = await response.read()

        stream = BytesIO(audio_data)

        audio = discord.FFmpegPCMAudio(stream, pipe=True)
        vc.play(audio)

    except Exception as e:
        traceback.print_exc()
        print(e)


#async def play(interaction: discord.Interaction,link: str):
#        vn = uuid.uuid4()
#        yt_opts = {
#            # 'cookiesfrombrowser': ('firefox', None, None, None),
#            'cookiefile': fr'{os.path.abspath(os.path.curdir)}/cookies.txt',
#            'format_sort': ['vcodec:h264'],
#            'format': 'bestaudio/best',
#            'http_headers': {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
#                                           'AppleWebKit/537.36 (KHTML, like Gecko)'
#                                           'Chrome/120.0.0.0 Safari/537.36'},
#            'outtmpl': {'default': fr'{os.path.abspath(os.path.curdir)}/{vn}.%(ext)s'},
#            'postprocessors': [{  # Extract and convert audio using FFmpeg
#                'key': 'FFmpegExtractAudio',
#                'preferredcodec': 'mp3',  # Options: 'mp3', 'm4a', 'wav', 'opus', 'flac'
#                'preferredquality': '192',  # Bitrate quality (e.g., '192', '320')
#            }]
#        }
#        ytd = yt_dlp.YoutubeDL(params=yt_opts)
#        ytd.download(link)
#        vc: discord.VoiceClient
#        guild = interaction.guild
#        if interaction.user.voice.channel:
#            try:
#            vc: discord.VoiceClient = await guild.voice_channels[0].connect()
#            audiofile = discord.FFmpegPCMAudio(pipe=True,source=fr"{os.path.abspath(os.path.curdir)}\{vn}.mp3",executable=r"C:\Users\tamim\PycharmProjects\didybot\ffmpeg.exe")
#            await vc.play(audiofile,after=lambda e: print("done"))
#            await interaction.send("Playing..")


async def tts_autocomplete(
        interaction: discord.Interaction,
        current: str
        ) -> typing.List[app_commands.Choice[str]]:
    langs = gtts.tts.tts_langs().keys()

    return [
        app_commands.Choice(name=gtts.tts.tts_langs().get(lang), value=lang)
        for lang in langs if current.lower() in gtts.tts.tts_langs().get(lang).lower()
    ][:25]

@bot.tree.command(name="ttslang", description="Changes the voice language used by the tts")
@app_commands.autocomplete(lang=tts_autocomplete)
async def ttslang(interaction: discord.Interaction, lang: str):
    ttsdb = None
    ttscursor = None
    try:
        ttsdb = dbpool.connection()
        ttscursor = ttsdb.cursor()
        ttscursor.execute(f"UPDATE TTS_{interaction.guild.id} SET LANGUAGE=%s WHERE ID=%s",(lang,interaction.user.id))
        await interaction.response.send_message(f"Your language was changed to: {gtts.tts.tts_langs().get(lang)}")
    except Exception as e:
        traceback.print_exc()
    finally:
        if ttscursor:
            ttscursor.close()
        if ttsdb:
            ttsdb.close()


@bot.tree.command(name="ttsmodel", description="Changes the model for tts (gtts (google) or fishtts (fish audio))")
async def ttsmodel(interaction: discord.Interaction, model: Literal['gtts', 'fishtts']):
    ttsdb = None
    ttscursor = None
    try:
        ttsdb = dbpool.connection()
        ttscursor = ttsdb.cursor()
        ttscursor.execute(f"UPDATE TTS_{interaction.guild.id} SET MODELTYPE=%s WHERE ID=%s",(model,interaction.user.id))
        await interaction.response.send_message(f"Your model was changed to: {model}")
    except Exception as e:
        traceback.print_exc()
    finally:
        if ttscursor:
            ttscursor.close()
        if ttsdb:
            ttsdb.close()

@bot.tree.command(name="modelid", description="Used for fish audio (get the ids from https://fish.audio/app/discovery/)")
async def ttsmodel(interaction: discord.Interaction, model: str):
    ttsdb = None
    ttscursor = None
    try:
        ttsdb = dbpool.connection()
        ttscursor = ttsdb.cursor()
        ttscursor.execute(f"UPDATE TTS_{interaction.guild.id} SET MODELID=%s WHERE ID=%s",(model,interaction.user.id))
        await interaction.response.send_message(f"Your model id was changed to: {model}")
    except Exception as e:
        traceback.print_exc()
    finally:
        if ttscursor:
            ttscursor.close()
        if ttsdb:
            ttsdb.close()

@bot.tree.command(name="genaimodelid", description="Used for fish audio (get the ids from https://fish.audio/app/discovery/)")
async def ttsmodel(interaction: discord.Interaction, model: str):
    ttsdb = None
    ttscursor = None
    try:
        ttsdb = dbpool.connection()
        ttscursor = ttsdb.cursor()
        ttscursor.execute(f"UPDATE TTS_{interaction.guild.id} SET MODELID=%s WHERE ID=%s",(model,974297735559806986))
        await interaction.response.send_message(f"Genai's model id was changed to: {model}")
    except Exception as e:
        traceback.print_exc()
    finally:
        if ttscursor:
            ttscursor.close()
        if ttsdb:
            ttsdb.close()

@bot.command()
async def forcestop(ctx):
    voice_channel = ctx.author.voice.channel

    if ctx.voice_client is None:
        return
    else:
        vc = ctx.voice_client

    vc.stop()

@bot.tree.command(name="join", description="Makes the bot join the voice chat.")
async def command(interaction: discord.Interaction):
    if interaction.user.voice:
        await interaction.user.voice.channel.connect()
        await interaction.response.send_message("Joined vc successfully.")
    else:
        await interaction.response.send_message("You are not in vc", ephemeral=True)


def generatetts(ttstype, lang, reference_id, *, message: str,ctx: Context):
    
    if ttstype == "gtts":
        ttsmsg = gTTS(message, lang=lang, slow=False)
        stream = BytesIO()
        ttsmsg.write_to_fp(stream)
        stream.seek(0)
        return discord.FFmpegPCMAudio(stream,pipe=True)
    elif ttstype == "fishtts":
        try:
            formatted_message = ""
            for word in message.split(" "):
                if word.startswith("https://"):
                    word = ". Link."
                if len(demoji.findall(word)) != 0:
                    word = demoji.replace_with_desc(word).replace(":", "")+ " emoji "
                print(word)
                formatted_message+=word+" "
            if len(ctx.message.attachments) == 1:
                formatted_message += " With an attachment."
            elif len(ctx.message.attachments) > 1:
                formatted_message += " With attachments"
            audio = fishttsclient.tts.stream(text=formatted_message, model="s2.1-pro-free", reference_id=reference_id)
            stream = BytesIO(audio.collect())
            stream.seek(0)
            return discord.FFmpegPCMAudio(stream, pipe=True)
        except APIError:
            ctx.message.reply(f"Cant send tts message probably because of your modelid. \n modelid: {reference_id}")
        except Exception as e:
            print(f"Unknown error (ping tamim)\nError: \n{e}\n Traceback:\n {traceback.print_exc()}")
    return logging.error("Invalid Arguments")


last_user_talked = None
@bot.command()
async def tts(ctx: Context, *, msg):
    global ttsqueue
    global last_user_talked
    voice_client = bot.get_guild(ctx.guild.id).voice_client
    if not voice_client:
        return await ctx.reply("Bot is currently not in voice chat. (use /join)")
    try:
        vc = bot.get_guild(ctx.guild.id).voice_client
    except Exception as e:
        traceback.print_exc()
        print(e)
  # if ctx.voice_client is None and ctx.author.id != 974297735559806986:
   #     vc = await ctx.author.voice.channel.connect()
   # elif ctx.author.id == 974297735559806986:
   #     vc = bot.get_guild(923620715457048596).voice_client
   # else:
   #     vc = ctx.voice_client

    ttsdb = None
    ttscursor = None
    done = True
    try:
        ttsdb = dbpool.connection()
        ttscursor = ttsdb.cursor()
        ttscursor.execute("SELECT * FROM BANNED_USERS")
        if ctx.author.id in ttscursor.fetchall():
            return await ctx.send(f"Fuck you you are banned from using tts <@{ctx.author.id}>")
        ttsqueue['guilds'][f'{ctx.guild.id}'].append(f"{ctx.author.id},{msg}")
        while len(ttsqueue['guilds'][f'{ctx.guild.id}']) != 0:
            while vc.is_playing():
                await asyncio.sleep(0)
            if len(ttsqueue['guilds'][f'{ctx.guild.id}']) != 0:
                ttsrequest = ttsqueue['guilds'][f'{ctx.guild.id}'][0].split(",",1)
            else:
                break

            ttscursor.execute(f"""CREATE TABLE IF NOT EXISTS TTS_{ctx.guild.id}(
                                        ID BIGINT PRIMARY KEY,
                                        LANGUAGE varchar(255) NOT NULL,
                                        MODELTYPE varchar(255) NOT NULL,
                                        MODELID varchar(255) NOT NULL
                                        );""")

            insert_query = f"""INSERT IGNORE INTO TTS_{ctx.guild.id}(ID, LANGUAGE,MODELTYPE,MODELID)
                                   VALUES (%s, %s,%s,%s);"""
            ttscursor.execute(insert_query, (ttsrequest[0], "en", "gtts", "7a5fad9a7eb3442ca187d6a469912921"))
            ttsdb.commit()

            check_type = f"SELECT MODELTYPE FROM TTS_{ctx.guild.id} WHERE ID=%s"
            ttscursor.execute(check_type,(ttsrequest[0],))
            getmodel = ttscursor.fetchone()


            if getmodel[0] == 'gtts':
                select_query = f"SELECT LANGUAGE FROM TTS_{ctx.guild.id} WHERE ID=%s"
                ttscursor.execute(select_query, (ttsrequest[0],))

                getlang = ttscursor.fetchone()
                if getlang is None:
                    user_language = "en"
                else:
                    user_language = getlang[0]

                #if last_user_talked == ttsrequest[0]:
                #    ttsmsg = gTTS(text=ttsrequest[1], lang=user_language,slow=False)
                #else:
                #    ttsmsg = gTTS(text=f"{ctx.author.display_name} said: {ttsrequest[1]}", lang=user_language,slow=False)

                last_user_talked = ttsrequest[0]


                ttsaudio = await asyncio.to_thread(generatetts,ttstype="gtts",lang=user_language,reference_id=None,message=ttsrequest[1],ctx=ctx)

                if ctx.author.voice.channel == vc.channel:
                    try:
                        vc.play(ttsaudio)
                    except ClientException:
                        ttsqueue['guilds'][f'{ctx.guild.id}'] = []
                        break
                else:
                    print(ctx.author.voice.channel + " " + vc.channel)

                try:
                    ttsqueue['guilds'][f'{ctx.guild.id}'].popleft()
                except IndexError:
                    print("no more messages in queue")
            elif getmodel[0] == 'fishtts':

                try:
                    idquery = f"SELECT MODELID FROM TTS_{ctx.guild.id} WHERE ID=%s"
                    ttscursor.execute(idquery,(ttsrequest[0],))

                    modelid = ttscursor.fetchone()

                    print(f"""
                                    RAWQUEUE: {ttsqueue}
                                    TTSREQUEST: {ttsrequest}
                                    MODELGOTTEN: {getmodel[0]}
                                    MODELID: {modelid[0]}
                                """)

                    audio = await asyncio.to_thread(generatetts,ttstype="fishtts",lang=None,reference_id=modelid[0],message=ttsrequest[1],ctx=ctx)
                    try:
                        vc.play(audio)
                    except ClientException:
                        ttsqueue['guilds'][f'{ctx.guild.id}'] = collections.deque()
                        break
                    try:
                        ttsqueue['guilds'][f'{ctx.guild.id}'].popleft()
                    except IndexError:
                        print("no more messages in queue")
                except Exception as e:
                    traceback.print_exc()
                    print(e)


    except Exception as e:
        traceback.print_exc()
    finally:
        if ttscursor:
            ttscursor.close()
        if ttsdb:
            ttsdb.close()




@bot.tree.command(name="avif",description="Converts video or video link to convert into avif (same as gif but smaller size)")
async def avif(interaction: discord.Interaction, video:discord.Attachment=None, videolink:str=None):
    if video is None and videolink is None:
        await interaction.response.send_message("You didnt put anything to convert")
        return
    if video is not None and videolink is not None:
        await interaction.response.send_message("Only use one type of input.")
        return

    if video and not videolink:
        try:
            await interaction.response.send_message("Wait for conversion")
            vn = uuid.uuid4()
            file = await video.save(fp=str(vn)+"."+video.filename.split(".",1)[1])
            print(str(vn)+"."+video.filename.split(".",1)[1])
            ffmpeg_cmd = [
                'ffmpeg',
                '-y',
                '-i', os.path.abspath(os.path.curdir+rf"/"+str(vn)+"."+video.filename.split(".",1)[1]),
                '-c:v', 'libsvtav1',
                '-crf', '30',
                '-preset', '12',
                '-svtav1-params', 'threads=2',
                '-b:v', '0',
                '-f', 'avif',
                '-loop', '0',
                '-pix_fmt', 'yuv420p',
                os.path.abspath(os.path.curdir + rf"/"+str(vn))+".avif"
            ]

            prc = subprocess.run(ffmpeg_cmd, capture_output=True,text=True,check=True)
            print(prc.returncode)
            if prc.returncode == 0:
                convertedVideo = discord.File(os.path.abspath(os.path.curdir + rf"/"+str(vn))+".avif")
                await interaction.edit_original_response(content=None, attachments=[convertedVideo])
                del prc
                del convertedVideo
            else:
                await interaction.edit_original_response(content="Conversion failed")
                print(prc.returncode)
                del prc


            os.remove(str(vn)+"."+video.filename.split(".",1)[1])
            os.remove(os.path.abspath(os.path.curdir + rf"/"+str(vn))+".avif")
        except Exception as e:
            traceback.print_exc()
            print(e)

    elif videolink and not video:
        try:
            await interaction.response.send_message("Wait for download/conversion.")
            vn = uuid.uuid4()
            yt_opts ={
                'cookiefile': fr'{os.path.abspath(os.path.curdir)}/cookies.txt',
                'format_sort': ['vcodec:h264'],
                'extractor_args': {'youtube': {'player_client': ['default', 'web_embedded']}},
                'http_headers': {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                                               'AppleWebKit/537.36 (KHTML, like Gecko)'
                                               'Chrome/120.0.0.0 Safari/537.36'},
                'outtmpl': {'default': fr'{os.path.abspath(os.path.curdir)}/{vn}.%(ext)s'},

            }
            with yt_dlp.YoutubeDL(yt_opts) as yt:
                yt.download(videolink)
            ffmpeg_cmd = [
                'ffmpeg',
                '-y',
                '-i', os.path.abspath(os.path.curdir+"/"+str(vn)+".mp4"),
                '-c:v', 'libsvtav1',
                '-crf', '30',
                '-b:v', '0',
                '-f', 'avif',
                '-preset', '12',
                '-svtav1-params', 'threads=2',
                '-loop', '0',
                '-pix_fmt', 'yuv420p',
                os.path.abspath(os.path.curdir + rf"/" + str(vn)) + ".avif"
            ]

            prc = subprocess.run(ffmpeg_cmd, capture_output=True, text=True, check=True)
            print(prc.returncode)
            if prc.returncode == 0:
                converted = discord.File(os.path.abspath(os.path.curdir) + '/' + str(vn) + ".avif")
                await interaction.edit_original_response(content=None, attachments=[converted])
                del prc
                del converted
            else:
                await interaction.edit_original_response(content="Conversion failed.")
                del prc


            os.remove(os.path.abspath(os.path.curdir+"/"+str(vn)+".mp4"))
            os.remove(os.path.abspath(os.path.curdir + rf"/" + str(vn)) + ".avif")
        except Exception as e:
            traceback.print_exc()
            print(e)




async def run():
    try:
        await bot.start(os.getenv("secret_key"))
    except KeyboardInterrupt:
        await bot.close()

async def main():
    await asyncio.gather(run(),checkForUpdate())

asyncio.run(main())
