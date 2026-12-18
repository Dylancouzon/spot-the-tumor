"""Record two reproducible moves with actual client-side game audio."""

import base64
from pathlib import Path
from subprocess import run
from time import monotonic

from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    dims = {"width": 1080, "height": 1920}
    context = b.new_context(
        viewport=dims, record_video_size=dims, record_video_dir=".record"
    )
    context.add_init_script("""
 const connect=AudioNode.prototype.connect;
 AudioNode.prototype.connect=function(dest,...args){
   if(dest===this.context.destination){
     if(!window.rec){
       window.stream=this.context.createMediaStreamDestination()
       window.parts=[]
       window.rec=new MediaRecorder(stream.stream)
       rec.ondataavailable=e=>parts.push(e.data)
       window.recTime=performance.now()
       rec.start()
     }
     connect.call(this,stream)
   }
   return connect.call(this,dest,...args)
 }
 """)
    start = monotonic()
    page = context.new_page()
    page.route(
        "**/portrait",
        lambda r: r.fulfill(
            content_type="text/html",
            body='<style>body{margin:0;background:#0c0c14}iframe{transform:scale(2.5);transform-origin:0 0;border:none}</style><iframe width="432" height="768" src="/"></iframe>',
        ),
    )
    page.goto("http://localhost:7855/portrait")
    frame = page.frames[1]
    frame.wait_for_function(
        "document.querySelector('#hint').textContent.startsWith('Tap')"
    )
    frame.add_style_tag(content="#slide{cursor:crosshair}footer{margin-top:10px}")
    page.wait_for_timeout(150)
    trim = monotonic() - start
    time0 = frame.evaluate("performance.now()")
    page.wait_for_timeout(1050)
    # A demonstrative miss followed by a hit on the second slide.
    for i, (x, y) in enumerate(
        [(0.65, 0.35), (0.6813, 0.201), (0.50, 0.49), (0.4, 0.5)]
    ):
        box = frame.locator("#slide").bounding_box()
        xx = box["x"] + x * box["width"]
        yy = box["y"] + y * box["height"]
        page.mouse.move(box["x"] + 0.38 * box["width"], box["y"] + 0.60 * box["height"])
        page.mouse.move(xx, yy, steps=26)
        page.wait_for_timeout(400)
        page.mouse.click(xx, yy)
        frame.wait_for_selector("aside.revealed")
        print(frame.inner_text("#copy"), flush=True)
        if i < 3:
            frame.wait_for_function(
                f"document.querySelector('#stamp').textContent.includes('0{i + 2}') && document.querySelector('#hint').textContent.startsWith('Tap')"
            )
            page.wait_for_timeout(300)
    frame.wait_for_function(
        "Math.abs(document.querySelector('#stats').getBoundingClientRect().top)<3"
    )
    page.wait_for_timeout(3500)
    frame.evaluate(
        "document.querySelector('#review').scrollIntoView({behavior:'smooth'})"
    )
    page.wait_for_timeout(2300)
    frame.evaluate("document.querySelector('#nextPatch').click()")
    page.wait_for_timeout(1700)
    frame.evaluate(
        "document.querySelector('#sampling').scrollIntoView({behavior:'smooth'})"
    )
    page.wait_for_timeout(1600)
    frame.evaluate("""async()=>{
      const slider=document.querySelector('#budget');
      for(let i=7;i<=24;i++){
        slider.value=i;
        slider.dispatchEvent(new Event('input'));
        await new Promise(r=>setTimeout(r,125));
      }
    }""")
    page.wait_for_timeout(2000)
    recording = frame.evaluate(
        """async()=>{await new Promise(r=>{rec.onstop=r;rec.stop()});return new Promise(resolve=>{let reader=new FileReader();reader.onload=()=>resolve([reader.result,recTime]);reader.readAsDataURL(new Blob(parts))})}"""
    )
    offset = int(recording[1] - time0)
    audio = Path(".record/game-audio.webm")
    audio.write_bytes(base64.b64decode(recording[0].split(",")[1]))
    context.close()
    video = page.video.path()
    b.close()
run(
    [
        "ffmpeg",
        "-loglevel",
        "error",
        "-y",
        "-ss",
        str(trim),
        "-i",
        str(video),
        "-i",
        str(audio),
        "-filter:a",
        f"adelay={offset}:all=1,volume=2.4,apad",
        "-shortest",
        "-c:a",
        "aac",
        "-c:v",
        "libx264",
        "-crf",
        "16",
        "-preset",
        "fast",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "spot-the-tumor.mp4",
    ],
    check=True,
)
video.unlink()
audio.unlink()
