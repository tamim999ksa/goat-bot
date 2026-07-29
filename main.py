import concurrent.futures
import datetime
import json
import os
import pathlib
import random
import asyncio.subprocess
import threading
import uuid

import requests
import yt_dlp
import discord
import nextcord.emoji
from nextcord.ext import commands
from dotenv import load_dotenv

bot = commands.Bot(command_prefix="!",intents=discord.Intents.all())

load_dotenv()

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
            "Authorization": "Bearer ptlc_L28FElCGcagO9YyrOMPsNE5dp5kLuehvyz9gud1WcHz"
        }
    ).json()
    plrcount = len(plrs.get('players'))
    check = requests.get(
        "https://control.sparkedhost.us/api/client/servers/26d0069e-84b7-4408-90fb-432652b9a90b/resources",
        headers={
            "Authorization": f"Bearer ptlc_L28FElCGcagO9YyrOMPsNE5dp5kLuehvyz9gud1WcHz"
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
                        Players: {plrcount}"""
    )
    await interaction.send(embed=embed)


@bot.slash_command()
async def startserver(interaction: nextcord.Interaction):
    check = requests.get(
    "https://control.sparkedhost.us/api/client/servers/26d0069e-84b7-4408-90fb-432652b9a90b/resources",
    headers={
      "Authorization": f"Bearer ptlc_L28FElCGcagO9YyrOMPsNE5dp5kLuehvyz9gud1WcHz"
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
                "Authorization": "Bearer ptlc_L28FElCGcagO9YyrOMPsNE5dp5kLuehvyz9gud1WcHz"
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




@bot.event
async def on_message(msg):
    if msg.author.id != bot.user.id or not msg.author.bot:
        if "instagram" in msg.content or "tiktok" in msg.content:
            if msg.content.startswith("https://"):
                if "photo" in msg.content:
                    vn = uuid.uuid4()
                    prc = await asyncio.subprocess.create_subprocess_exec(*['gallery-dl.exe', '-f' f'{vn}.jpg', '-D', fr'C:\Users\tamim\PycharmProjects\didybot', f'{msg.content}'])
                    await prc.communicate()
                    await msg.delete()
                    photo = nextcord.File(fr"{os.path.abspath(os.path.curdir)}/{vn}.jpg")
                    await msg.channel.send(f"Sent by <@{msg.author.id}>:", file=photo)
                    print(fr"C:\Users\tamim\PycharmProjects\didybot\{vn}.jpg")
                    os.remove(fr"{os.path.abspath(os.path.curdir)}/{vn}.jpg")
                else:
                    vn = uuid.uuid4()
                    yt_opts = {
                                'cookiesfrombrowser': ('firefox', None, None, None),
                                'format_sort': ['vcodec:h264'],
                                'http_headers': {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                                'AppleWebKit/537.36 (KHTML, like Gecko)'
                                'Chrome/120.0.0.0 Safari/537.36'},
                                'outtmpl': {'default': fr'{os.path.abspath(os.path.curdir)}/{vn}.%(ext)s'},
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
    else:
        print("bot sent message")


@bot.command()
async def say(ctx, guild, *, msg):
    if ctx.author.id == 756504591725756537:
        await guild.get_channel(1065695066821247027).send(msg)


bot.run("MTQ4NzkwODAwNjQwMTQxMzI2NA.GvaXY7.U2Y2QAPQk78_pivUi9P0MyNbmkNHmDXwQLlo6M")