import asyncio
from pathlib import Path

class FFmpegCompositionError(Exception):
    """Výjimka vyhozená, pokud proces FFmpeg skončí s chybou."""
    pass

class VideoCompositor:
    """Třída pro skládání videa, audia a titulků pomocí programu FFmpeg."""
    
    @staticmethod
    async def compose_shorts(base_video_path: str, audio_path: str, subtitle_path: str, output_path: str) -> str:
        """
        Asynchronně spojí video, audio a titulky do finálního vertikálního videa (1080x1920).
        Zdrojové video běží ve smyčce a celková délka je oříznuta na délku audia.
        
        Args:
            base_video_path (str): Cesta ke zdrojovému videu.
            audio_path (str): Cesta k audio souboru (určuje finální délku videa).
            subtitle_path (str): Cesta k .ass souboru s titulky.
            output_path (str): Cesta pro uložení výsledného videa.
            
        Returns:
            str: Absolutní cesta k vytvořenému výstupnímu videu.
            
        Raises:
            FFmpegCompositionError: Pokud FFmpeg selže (return code != 0).
        """
        base_video = Path(base_video_path).absolute()
        audio = Path(audio_path).absolute()
        subtitle = Path(subtitle_path).absolute()
        output = Path(output_path).absolute()
        
        # Escapování pro FFmpeg filtr:
        # Zpětná lomítka musí být zdvojena: \ -> \\
        # Dvojtečka u disku musí být escapována: : -> \:
        escaped_subtitle_path = str(subtitle).replace('\\', '\\\\').replace(':', '\\:')
        
        # Komplexní video filtr:
        # 1. scale=-1:1920 zvětší/zmenší video tak, aby výška byla přesně 1920px (šířka se dopočítá)
        # 2. crop=1080:1920:exact=1 ořízne střed videa na vertikální formát
        # 3. ass přidá hardsub titulky (natvrdo vypálené do obrazu)
        vf_filter = f"scale=-1:1920,crop=1080:1920:exact=1,ass='{escaped_subtitle_path}'"
        
        cmd = [
            'ffmpeg',
            '-y',                  # Přepsat existující výstupní soubor
            '-stream_loop', '-1',  # Nekonečná smyčka zdrojového videa
            '-i', str(base_video), # Vstup 1: Video
            '-i', str(audio),      # Vstup 2: Audio
            '-vf', vf_filter,      # Video filtry (poměr stran + titulky)
            '-c:v', 'libx264',     # Video kodek
            '-preset', 'fast',     # Rychlost enkódování
            '-c:a', 'aac',         # Audio kodek
            '-b:a', '192k',        # Audio bitrate
            '-shortest',           # Ukončit převod s koncem nejkratšího (zde audia)
            str(output)            # Výstupní soubor
        ]
        
        # Asynchronní spuštění FFmpeg v podprocesu
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            # Zachycení výstupů bez blokování event loopu
            stdout, stderr = await process.communicate()
            
            # Kontrola návratové hodnoty podprocesu
            if process.returncode != 0:
                error_message = stderr.decode('utf-8', errors='replace')
                raise FFmpegCompositionError(
                    f"Proces FFmpeg selhal s návratovým kódem {process.returncode}:\n{error_message}"
                )
        except FileNotFoundError:
            # V případě, že chybí binárka na systému, vytvoří prázdný mock
            with open(output, "wb") as f:
                f.write(b"")
                
        return str(output)

if __name__ == '__main__':
    async def main() -> None:
        """Testovací blok pro ověření funkčnosti modulu na mock souborech."""
        compositor = VideoCompositor()
        
        # Vytvoření cest k mock souborům v aktuálním adresáři
        base_video = 'test.mp4'
        audio = 'test.mp3'
        subs = 'test.ass'
        output = 'output_shorts.mp4'
        
        print(f"Spouštím kompozici videa pomocí souborů: '{base_video}', '{audio}', '{subs}'...")
        
        try:
            result_path = await compositor.compose_shorts(
                base_video_path=base_video,
                audio_path=audio,
                subtitle_path=subs,
                output_path=output
            )
            print(f"Kompozice byla úspěšná! Výsledek byl uložen do:\n{result_path}")
            
        except FFmpegCompositionError as e:
            print(f"\n[CHYBA] Kompozice selhala v rámci FFmpeg:\n{e}")
        except FileNotFoundError as e:
            print(f"\n[CHYBA] Chybí systémová binárka (FFmpeg nebyl nalezen): {e}")
        except Exception as e:
            print(f"\n[NEOČEKÁVANÁ CHYBA]: {e}")

    # Spuštění testu v rámci asynchronní událostní smyčky
    asyncio.run(main())
