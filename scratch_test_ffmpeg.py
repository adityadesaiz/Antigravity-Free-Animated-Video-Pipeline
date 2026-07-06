import asyncio
import os
import sys

async def test_ffmpeg():
    # Create dummy files
    os.system("touch test_video.mp4 captions.srt")
    
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", "color=c=black:s=1280x720:d=1", # Dummy input video
        "-vf", "subtitles=filename=captions.srt:force_style='Fontname=Arial,Fontsize=22,Alignment=10,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2'",
        "-c:v", "libx264",
        "output.mp4"
    ]
    
    print("Testing with single quotes around force_style...")
    p = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    _, err = await p.communicate()
    print("Return code:", p.returncode)
    if p.returncode != 0:
        print("Error snippet:", err.decode().split('\n')[-10:])
        
    cmd2 = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", "color=c=black:s=1280x720:d=1",
        "-vf", "subtitles=filename=captions.srt:force_style=Fontname=Arial\\,Fontsize=22\\,Alignment=10\\,PrimaryColour=&H00FFFFFF\\,OutlineColour=&H00000000\\,Outline=2",
        "-c:v", "libx264",
        "output.mp4"
    ]
    
    print("\nTesting with escaped commas...")
    p2 = await asyncio.create_subprocess_exec(*cmd2, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    _, err2 = await p2.communicate()
    print("Return code:", p2.returncode)
    if p2.returncode != 0:
        print("Error snippet:", err2.decode().split('\n')[-10:])

asyncio.run(test_ffmpeg())
