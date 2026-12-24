"""Локальное распознавание изображений средствами Windows OCR."""
import asyncio
from pathlib import Path
import sys


def recognize_folder(folder):
    # Не меняем глобальное окружение Python при установке в папку проекта.
    deps = Path(__file__).resolve().parent / 'evidence' / 'ocr-deps'
    if deps.exists():
        sys.path.insert(0, str(deps))
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.globalization import Language
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage import StorageFile

    async def run():
        engine = OcrEngine.try_create_from_language(Language('ru'))
        if engine is None:
            engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            raise RuntimeError('В Windows не установлен доступный язык OCR')
        results = []
        for path in sorted(folder.glob('view-*.png')):
            stream = bitmap = None
            try:
                file = await StorageFile.get_file_from_path_async(str(path.resolve()))
                stream = await file.open_read_async()
                decoder = await BitmapDecoder.create_async(stream)
                bitmap = await decoder.get_software_bitmap_async()
                result = await engine.recognize_async(bitmap)
                results.append({'image': path.name, 'text': result.text})
            except Exception as exc:
                results.append({'image': path.name, 'error': str(exc)})
            finally:
                if bitmap is not None:
                    bitmap.close()
                if stream is not None:
                    stream.close()
        return results

    return asyncio.run(run())
