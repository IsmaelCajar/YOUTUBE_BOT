# ============================================================
# BOT DE MÚSICA PARA DISCORD
# Reproduce audio de YouTube directamente en canales de voz
# ============================================================

import asyncio
import discord
import yt_dlp
from discord.ext import commands

# Evita mensajes de error innecesarios de yt_dlp en la consola
yt_dlp.utils.bug_reports_message = lambda **kwargs: ''

# ------------------------------------------------------------
# CONFIGURACIÓN DE YT-DLP
# Opciones para descargar/extraer el audio de YouTube
# ------------------------------------------------------------
ytdl_format_options = {
    'format': 'bestaudio/best',       # descarga solo el mejor audio disponible
    'restrictfilenames': True,         # evita caracteres especiales en nombres de archivo
    'noplaylist': True,                # ignora playlists, solo reproduce un video
    'quiet': True,                     # no muestra logs en consola
    'no_warnings': True,               # no muestra advertencias
    'default_search': 'auto',          # permite buscar por nombre además de URL
    'source_address': '0.0.0.0',       # usa IPv4 para evitar problemas de red
}

# Opciones para FFmpeg (el programa que procesa el audio)
ffmpeg_options = {
    'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',  # reconecta si se corta
    'options': '-vn',  # -vn significa "no video", solo audio
}

# Instancia de yt_dlp con la configuración definida arriba
ytdl = yt_dlp.YoutubeDL(ytdl_format_options)


# ------------------------------------------------------------
# CLASE YTDLSource
# Se encarga de obtener el audio de YouTube y prepararlo
# para que Discord lo pueda reproducir
# ------------------------------------------------------------
class YTDLSource(discord.PCMVolumeTransformer):
    def __init__(self, source, *, data, volume=0.5):
        super().__init__(source, volume)  # volumen inicial: 50%
        self.data = data
        self.title = data.get('title')   # título del video
        self.url = data.get('url')       # URL del stream de audio

    @classmethod
    async def from_url(cls, url, *, loop=None, stream=False):
        """
        Recibe una URL de YouTube y devuelve un objeto de audio listo para reproducir.
        stream=True → reproduce sin descargar (más rápido)
        stream=False → descarga primero, luego reproduce
        """
        loop = loop or asyncio.get_event_loop()

        # extract_info se ejecuta en un hilo separado para no bloquear el bot
        data = await loop.run_in_executor(None, lambda: ytdl.extract_info(url, download=not stream))

        # Si es una playlist, toma solo el primer video
        if 'entries' in data:
            data = data['entries'][0]

        if stream:
            # Modo streaming: usa la URL directa del audio
            filename = data['url']
            source = discord.FFmpegPCMAudio(
                filename,
                before_options='-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
                options='-vn'
            )
        else:
            # Modo descarga: usa el archivo descargado localmente
            filename = ytdl.prepare_filename(data)
            source = discord.FFmpegPCMAudio(filename, options='-vn')

        return cls(source, data=data)


# ------------------------------------------------------------
# COG DE MÚSICA
# Un Cog es una forma de organizar comandos relacionados
# en una sola clase
# ------------------------------------------------------------
class Music(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    async def join(self, ctx, *, channel: discord.VoiceChannel):
        """Hace que el bot se una a un canal de voz específico"""
        if ctx.voice_client is not None:
            return await ctx.voice_client.move_to(channel)  # si ya está en uno, se mueve
        await channel.connect()

    @commands.command()
    async def yt(self, ctx, *, url):
        """Reproduce audio desde una URL de YouTube"""
        async with ctx.typing():  # muestra "escribiendo..." mientras carga
            player = await YTDLSource.from_url(url, loop=self.bot.loop, stream=True)
            ctx.voice_client.play(player, after=lambda e: print(f'Error: {e}') if e else None)
        await ctx.send(f'Now playing: {player.title}')

    @commands.command()
    async def stream(self, ctx, *, url):
        """Igual que !yt pero más explícito sobre el modo streaming"""
        async with ctx.typing():
            player = await YTDLSource.from_url(url, loop=self.bot.loop, stream=True)
            ctx.voice_client.play(player, after=lambda e: print(f'Error: {e}') if e else None)
        await ctx.send(f'Now playing: {player.title}')

    @commands.command()
    async def volume(self, ctx, volume: int):
        """Cambia el volumen del bot (0-100)"""
        if ctx.voice_client is None:
            return await ctx.send("No estoy conectado a un canal de voz.")
        ctx.voice_client.source.volume = volume / 100
        await ctx.send(f"Volumen cambiado a {volume}%")

    @commands.command()
    async def stop(self, ctx):
        """Detiene la música y desconecta el bot del canal de voz"""
        await ctx.voice_client.disconnect()

    # ensure_voice se ejecuta ANTES de los comandos yt y stream
    # Verifica que el bot esté en un canal de voz antes de intentar reproducir
    @yt.before_invoke
    @stream.before_invoke
    async def ensure_voice(self, ctx):
        if ctx.voice_client is None:
            if ctx.author.voice:
                # El usuario está en un canal → el bot se une automáticamente
                await ctx.author.voice.channel.connect()
            else:
                await ctx.send("Primero debes unirte a un canal de voz.")
                raise commands.CommandError("Usuario no está en un canal de voz.")
        elif ctx.voice_client.is_playing():
            ctx.voice_client.stop()  # detiene lo que suena para reproducir lo nuevo


# ------------------------------------------------------------
# CONFIGURACIÓN DEL BOT
# ------------------------------------------------------------
intents = discord.Intents.default()
intents.message_content = True  # permite leer el contenido de los mensajes
intents.members = True
intents.presences = True

bot = commands.Bot(
    command_prefix=commands.when_mentioned_or("!"),  # acepta !comando o @bot comando
    description='Bot de música con YouTube',
    intents=intents,
)


@bot.event
async def on_ready():
    print(f'Bot conectado como {bot.user} (ID: {bot.user.id})')


# ------------------------------------------------------------
# INICIO DEL BOT
# ------------------------------------------------------------
async def main():
    async with bot:
        await bot.add_cog(Music(bot))           # registra el Cog de música
        await bot.start('TU TOKEN AQUI')        # reemplaza con tu token

asyncio.run(main())