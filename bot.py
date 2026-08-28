import discord
from discord.ext import commands 
from discord import app_commands
import yt_dlp
import asyncio
import os
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv('DISCORD_TOKEN')

class Client(commands.Bot):
    async def on_ready(self):
        print(f'Logged on as {self.user}!')

        try:
            synced = await self.tree.sync()
            print(f'Synced {len(synced)} global commands')
        except Exception as e:
            print(f'Error syncing commands: {e}')


    async def on_message(self, message):
        if message.author == self.user:
            return

        if message.content.startswith('hello'):
            await message.channel.send(f'Hi there {message.author}')

    


intents = discord.Intents.default()
intents.message_content = True
client = Client(command_prefix = "!", intents=intents)



@client.tree.command(name="hello", description="Say hello!")
async def sayHello(interaction: discord.Interaction):
    await interaction.response.send_message("Hi there!")

#youtube audio code

#aduio extract settings
ytdl_format_options = {
    'format' : 'bestaudio/best',
    'noplaylist' : True,
    'quiet' : True,
}

#ffmpeg options for reconnecting

ffmpeg_options = {
    'before_options':'-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
    'options': '-vn' #vn = no video
}

class MusicControls(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None) #timeout = none means the buttons will continue to keep working even after a while

    @discord.ui.button(label="Pause",style=discord.ButtonStyle.secondary, emoji="⏸️")
    async def pause_button(self, interaction: discord.Interaction, buttton: discord.ui.Button):
        voice_client = interaction.guild.voice_client
        if voice_client and voice_client.is_playing():
            await interaction.response.send_message("⏸️ Paused music!", ephemeral=True)
            voice_client.pause()
        else:
            await interaction.response.send_message("Nothing is currently playing.", ephemeral=True)

    @discord.ui.button(label="Resume",style=discord.ButtonStyle.secondary, emoji="▶️")
    async def resume_button(self, interaction: discord.Interaction, buttton: discord.ui.Button):
        voice_client = interaction.guild.voice_client
        if voice_client and voice_client.is_paused():
            await interaction.response.send_message("Resumed music", ephemeral=True)
            voice_client.resume()
        else:
            await interaction.response.send_message("Music is not paused", ephemeral=True)
    
    @discord.ui.button(label="Skip",style=discord.ButtonStyle.secondary, emoji="⏭️")
    async def skip_button(self, interaction: discord.Interaction, buttton: discord.ui.Button):
        voice_client = interaction.guild.voice_client
        if voice_client and voice_client.is_playing():
            await interaction.response.send_message("Skipped to the next song", ephemeral=True)
            voice_client.stop() #should auto trigger play_next func
        else:
            await interaction.response.send_message("Nothingto skip", ephemeral=True)

    @discord.ui.button(label="Exit",style=discord.ButtonStyle.secondary, emoji="⏹️")
    async def exit_button(self, interaction: discord.Interaction, buttton: discord.ui.Button):
        voice_client = interaction.guild.voice_client
        if voice_client and voice_client.is_connected():
            await interaction.response.send_message("👋 Disconnected from the voice channel and cleared the queue!",ephemeral=True)
            song_queue.clear()
            await voice_client.disconnect()
        else:
            await interaction.response.send_message("Not in the voice channel", ephemeral=True)   

async def inactivity_timer(voice_client, text_channel):
    #waits 30 secs then disconnects bot
    await asyncio.sleep(30)

    #after 30 secs check if bot still connected and not playing anything
    if voice_client.is_connected() and not voice_client.is_playing():
        await voice_client.disconnect()
        await text_channel.send("💤 Left the channel due to inactivity")

song_queue =[]

def play_next(voice_client, text_channel):
    if len(song_queue) > 0:
        next_song= song_queue.pop(0) #get first song in list and remove
        next_song_url = next_song["url"]
        source = discord.FFmpegPCMAudio(next_song_url, **ffmpeg_options) #create audio source
        voice_client.play(source, after=lambda e: play_next(voice_client, text_channel)) #play audio and run function again after finish
        asyncio.run_coroutine_threadsafe(text_channel.send(f'🎵 Now playing: **{next_song["title"]}**', view=MusicControls()), client.loop)
    else:
        #queue is empty start inactivity timer
        asyncio.run_coroutine_threadsafe(inactivity_timer(voice_client, text_channel), client.loop)

@client.tree.command(name = "play",description="Play from youtube URL")
async def play(interaction: discord.Interaction,query: str):
    #check if user in vc
    if not interaction.user.voice:
        await interaction.response.send_message("Must be in voice channel to use command")
        return

    channel = interaction.user.voice.channel
    voice_client =  interaction.guild.voice_client

#connect bot to vc or move to user channel

    if not voice_client:
        voice_client = await channel.connect()
    elif voice_client.channel != channel:
        await voice_client.move_to(channel)

    #defer response bc extracting yt info takes a second
    await interaction.response.defer()

    #extract yt info in seperate thread so bot doesnt freezes 
    try: 
        def extract_info():
            with yt_dlp.YoutubeDL(ytdl_format_options) as ydl:
               # return ydl.extract_info(url, download= False) original code chang back if not work
               #if pasted link extract normal
               if query.startswith("http://") or query.startswith("https://"):
                   result = ydl.extract_info(query, download=False)
               #if just text search youtube and return first result
               else:
                   result = ydl.extract_info(f"ytsearch1:{query}", download=False)
               if 'entries' in result:
                   return result['entries'][0]
               return result
               
        info = await asyncio.to_thread(extract_info)
        audio_url = info['url']
        title = info.get('title','unknown title')

        #queue
        song_queue.append({"url": audio_url, "title": title})

        text_channel = interaction.channel

        #if bot nt playing anything start queue
        if not voice_client.is_playing():
            play_next(voice_client, text_channel)
            await interaction.followup.send(f'🔍 Found the track! Starting audio...')
        else:
            queue_position = len(song_queue)
            await interaction.followup.send(f'📝 Added to queue at position {queue_position}: **{title}**')
    except Exception as e:
        await interaction.followup.send(f'An error occured while trying to play audio: {e}')

@client.tree.command(name= "queue",description="See songs that are in the queue")
async def queue(interaction:discord.Interaction):
    #check if q is empty
    if len(song_queue) == 0 :
        await interaction.response.send_message("Queue is currently empty boss!", ephemeral=True)
        return
    queue_text = ""
    for index,song in enumerate(song_queue):
        queue_text += f"**{index + 1}.** {song['title']}\n"

        #10 song max so message doesnt break
        if index >= 9:
            queue_text += f"\n*...and {len(song_queue) - 10} more.*"
            break
    embed = discord.Embed(title="Upcoming Songs:",description= queue_text, color=discord.Color.og_blurple())
    await interaction.response.send_message(embed=embed)

@client.tree.command(name="skip", description="Skips current song")
async def skip(interaction: discord.Interaction):
    voice_client = interaction.guild.voice_client

    if voice_client and voice_client.is_playing():
        await interaction.response.send_message("⏭️Skipped current song!")
        voice_client.stop()
    else:
        await interaction.response.send_message("There is no audio playing currently", ephemeral=True)

@client.tree.command(name="pause",description="Pause current song")
async def pause(interaction:discord.Interaction):
    voice_client = interaction.guild.voice_client
    #check if connected and playing
    if voice_client and voice_client.is_playing():
        await interaction.response.send_message("Paused the song, use /resume to start it again")
        voice_client.pause()
    else:
        await interaction.response.send_message("There is no audio playing right now.", ephemeral=True)

@client.tree.command(name="resume",description="Resume paused song")
async def resume(interaction:discord.Interaction):
    voice_client = interaction.guild.voice_client
    #check if connected and paused
    if voice_client and voice_client.is_paused():
        await interaction.response.send_message("Resumed song!")
        voice_client.resume()
    else:
        await interaction.response.send_message("No music paused currently", ephemeral=True)

@client.tree.command(name="exit",description="Exit the voice chat")
async def exit(interaction:discord.Interaction):
    voice_client = interaction.guild.voice_client

    if voice_client and voice_client.is_connected():
        await interaction.response.send_message("👋 Disconnected from the voice channel and cleared the queue!")
        song_queue.clear() # clear q so next time its used will not play old music
        await voice_client.disconnect()
    else:
        await interaction.response.send_message("Not currently in a voice channel.", ephemeral=True)
client.run(TOKEN)


