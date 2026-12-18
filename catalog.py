import xml.etree.ElementTree as ET
from pathlib import Path

import requests

base = "https://camelyon-dataset.s3.us-west-2.amazonaws.com/"


def files(prefix):
    tree = ET.fromstring(
        requests.get(base, params={"prefix": "CAMELYON17/" + prefix + "/"}).content
    )
    return {
        Path(i.find("{*}Key").text).stem: int(i.find("{*}Size").text)
        for i in tree.findall("{*}Contents")
    }


if __name__ == "__main__":
    Path("raw").mkdir(exist_ok=True)
    images = files("images")
    annotations = files("annotations")
    stages = requests.get(base + "CAMELYON17/stages.csv").text
    Path("raw/stages.csv").write_text(stages)
    for k in annotations:
        print(
            k,
            images.get(k, 0) // 1000000,
            next(
                (s.split(",")[1] for s in stages.splitlines() if s.startswith(k)), None
            ),
        )
