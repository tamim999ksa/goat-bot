import concurrent.futures
import datetime
import io
import json
import os
import pathlib
import random
import asyncio.subprocess
import threading
import uuid

import github
import requests
import yt_dlp
import discord
import nextcord.emoji
from nextcord import ClientException
import gallery_dl

from nextcord.ext import commands
from dotenv import load_dotenv

bot = commands.Bot(command_prefix="d!",intents=discord.Intents.all())

load_dotenv()

github_auth = github.Auth.Token(os.getenv("github_secret"))
githubInstance = github.Github(auth=github_auth)
botGithub = githubInstance.get_repo("tamim999ksa/goat-bot")

currentversion = botGithub.get_commits()[0].commit.sha


@bot.event
async def on_ready():
    print("bot awake")

@bot.command()
async def hellobro(ctx):
    await ctx.send("hello")


@bot.slash_command()
async def serverstatus(interaction: nextcord.Interaction):
    statuscolor = None
    plrs = requests.get(
        "https://control.sparkedhost.us/api/client/servers/26d0069e-84b7-4408-90fb-432652b9a90b/players",
        headers={
            "Authorization": f"Bearer {os.getenv('pkey')}"
        }
    ).json()
    plrcount = len(plrs.get('players'))
    players = ""
    for i in plrs.get('players'):
        players +=i.get('name')+"\n"
    check = requests.get(
        "https://control.sparkedhost.us/api/client/servers/26d0069e-84b7-4408-90fb-432652b9a90b/resources",
        headers={
            "Authorization": f"Bearer {os.getenv('pkey')}"
        }
    )
    status = check.json()
    if status.get('attributes').get('current_state') == "starting":
        statuscolor = nextcord.Color.orange()
    elif status.get('attributes').get('current_state') == "offline":
        statuscolor = nextcord.Color.red()
    elif status.get('attributes').get('current_state') == "running":
        statuscolor = nextcord.Color.green()
    embed = nextcord.Embed(
        title="Server status",
        color=statuscolor,
        description=f"""Server is currently {status.get('attributes').get('current_state')}.
                        Players: {plrcount}
                        {players}"""
    )
    await interaction.send(embed=embed)




@bot.slash_command()
async def startserver(interaction: nextcord.Interaction):
    check = requests.get(
    "https://control.sparkedhost.us/api/client/servers/26d0069e-84b7-4408-90fb-432652b9a90b/resources",
    headers={
      "Authorization": f"Bearer {os.getenv('pkey')}"
    }
)
    status = check.json()
    if status.get('attributes').get('current_state') == "starting":
        await interaction.send("Server is currently starting. Please wait.")
    elif status.get('attributes').get('current_state') == "offline":
        await interaction.send("Starting server...")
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
            await interaction.send("Starting server...")
        else:
            await interaction.send("An error occurred.")
    elif status.get('attributes').get('current_state') == "running":
        await interaction.send("Server is already on.")

gallery_dl.config.load(f"{os.path.abspath(os.path.curdir)}/gdConfig.json")
@bot.event
async def on_message(msg):
    if msg.author.id != bot.user.id or not msg.author.bot:
        if bot.user in msg.mentions and msg.content == f"<@{bot.user.id}>":
            await msg.channel.send("https://cdn.discordapp.com/attachments/1487906189655277570/1531896773013143663/e946d224-d9e2-4b7c-b2e0-0b5dc44648e61.gif?ex=6a6ae18b&is=6a69900b&hm=e177666dc4a936b8afc410a47982f1c57ed64185c569bffc64b1c935127d9c1b&")
        if "instagram" in msg.content or "tiktok" in msg.content:
            if msg.content.startswith("https://"):
                if "photo" in msg.content:
                    vn = uuid.uuid4()
                    #prc = await asyncio.subprocess.create_subprocess_exec(*['gallery-dl.exe', '-f' f'{vn}.jpg', '-D', fr'C:\Users\tamim\PycharmProjects\didybot', f'{msg.content}'])
                    gallery_dl.config.set(("extractor",), "filename", f"{vn}"".{extension}")
                    gallery_dl.config.set(["extractor", ], "cookies", f"{os.path.abspath(os.path.curdir)}/cookies.txt")
                    imgdownload = gallery_dl.job.DownloadJob(msg.content).run()
                    await msg.delete()
                    photo = nextcord.File(fr"{os.path.abspath(os.path.curdir)}/{vn}.jpg")
                    await msg.channel.send(f"Sent by <@{msg.author.id}>:", file=photo)
                    os.remove(fr"{os.path.abspath(os.path.curdir)}/{vn}.jpg")
                else:
                    vn = uuid.uuid4()
                    yt_opts = {
                               # 'cookiesfrombrowser': ('firefox', None, None, None),
                        		'cookiefile': fr'{os.path.abspath(os.path.curdir)}/cookies.txt',
                        		'format_sort': ['vcodec:h264'],
                                'http_headers': {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                                'AppleWebKit/537.36 (KHTML, like Gecko)'
                                'Chrome/120.0.0.0 Safari/537.36'},
                                'outtmpl': {'default': fr'{os.path.abspath(os.path.curdir)}/{vn}.%(ext)s'}
                               }
                    ytd = yt_dlp.YoutubeDL(params=yt_opts)
                    ytd.download(msg.content)
                    #prc = await asyncio.subprocess.create_subprocess_exec(*[fr'C:\Users\tamim\PycharmProjects\didybot\yt-dlp.exe', msg.content, '--user-agent', "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36", '--cookies-from-browser', 'firefox', '-o', fr"C:\Users\tamim\PycharmProjects\didybot\{vn}.%(ext)s","-S","vcodec:h264"])
                    #await prc.communicate()
                    await msg.delete()
                    videofile = nextcord.File(fr"{os.path.abspath(os.path.curdir)}/{vn}.mp4")
                    await msg.channel.send(f"Sent by <@{msg.author.id}>:", file=videofile)
                  #  print(fr"C:\Users\tamim\PycharmProjects\didybot\{vn}.mp4")
                    os.remove(fr"{os.path.abspath(os.path.curdir)}/{vn}.mp4")
    await bot.process_commands(msg)


@bot.command()
async def say(ctx, guild, *, msg):
    if ctx.author.id == 756504591725756537:
        await guild.get_channel(1065695066821247027).send(msg)

async def checkForUpdate():
    while True:
        await asyncio.sleep(5)
        if currentversion != botGithub.get_commits()[0].commit.sha:
            embed = nextcord.Embed(
                title="BOT UPDATE",
                description=f"`{currentversion[:7]}` -> `{botGithub.get_commits()[0].commit.sha[:7]}`\n\nCommit Text: {botGithub.get_commits()[0].commit.message}\n \n Bot will shut down now and turn back on in a few seconds...",
                color=nextcord.Color.green()
            )
            await bot.get_guild(923620715457048596).get_channel(1065695066821247027).send(embed=embed)
            await bot.close()
            break


@bot.command()
async def testembed(ctx):
    embed = nextcord.Embed(
        title="BOT UPDATE",
        description=f"`{currentversion[:7]}` -> `{botGithub.get_commits()[0].commit.sha[:7]}`\n\nCommit Text: {botGithub.get_commits()[0].commit.message}\n \n Bot will shut down now and turn back on in a few seconds...",
        color=nextcord.Color.green()
    )
    await ctx.send(embed=embed)

#@bot.slash_command()
#async def play(interaction: nextcord.Interaction,link: str):
#        #vc = None
#        #vn = uuid.uuid4()
#        #yt_opts = {
#        #    # 'cookiesfrombrowser': ('firefox', None, None, None),
#        #    'cookiefile': fr'{os.path.abspath(os.path.curdir)}/cookies.txt',
#        #    'format_sort': ['vcodec:h264'],
#        #    'format': 'bestaudio/best',
#        #    'http_headers': {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
#        #                                   'AppleWebKit/537.36 (KHTML, like Gecko)'
#        #                                   'Chrome/120.0.0.0 Safari/537.36'},
#        #    'outtmpl': {'default': fr'{os.path.abspath(os.path.curdir)}/{vn}.%(ext)s'},
#        #    'postprocessors': [{  # Extract and convert audio using FFmpeg
#        #        'key': 'FFmpegExtractAudio',
#        #        'preferredcodec': 'mp3',  # Options: 'mp3', 'm4a', 'wav', 'opus', 'flac'
#        #        'preferredquality': '192',  # Bitrate quality (e.g., '192', '320')
#        #    }]
#        #}
#        #ytd = yt_dlp.YoutubeDL(params=yt_opts)
#        #ytd.download(link)
#        vc: nextcord.VoiceClient
#        if interaction.user.voice.channel:
#            vc: nextcord.VoiceClient = await interaction.user.voice.channel.connect()
#            audiofile = nextcord.FFmpegPCMAudio(source=r"C:\Users\tamim\PycharmProjects\didybot\7bca0e63-e157-4bb4-9f03-1dc8c4ea5f8c.mp3",executable=r"C:\Users\tamim\PycharmProjects\didybot\ffmpeg.exe")
#            await vc.play(audiofile,after=await vc.disconnect())
#            await interaction.send("Playing..")

async def run():
    try:
        await bot.start(os.getenv("secret_key"))
    except KeyboardInterrupt:
        await bot.close()

async def main():
    await asyncio.gather(run(),checkForUpdate())

asyncio.run(main())