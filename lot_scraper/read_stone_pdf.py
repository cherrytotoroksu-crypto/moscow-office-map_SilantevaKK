"""Извлечение текста из снимка каталога STONE в PDF."""
import argparse
import json
import tempfile
from io import BytesIO
from pathlib import Path

import pymupdf
from PIL import Image
from windows_ocr import recognize_folder


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('pdf', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp, pymupdf.open(args.pdf) as doc:
        folder = Path(temp)
        seen = set()
        for page in [doc[0]]:
            for image in page.get_images():
                xref, _, width, height = image[:4]
                if xref in seen or width < 1000 or height < 1000:
                    continue
                seen.add(xref)
                data = doc.extract_image(xref)['image']
                with Image.open(BytesIO(data)) as picture:
                    picture.thumbnail((1900, 2500))
                    picture.save(folder / f'view-{len(seen):04}.png')
                print('Извлечено изображений', len(seen), flush=True)
        results = recognize_folder(folder)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
