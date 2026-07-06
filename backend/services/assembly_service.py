import os
import logging
import asyncio
import re
from pathlib import Path
from datetime import timedelta
from backend.core.state_store import StateStore
from backend.config import PROJECTS_DIR

logger = logging.getLogger("AssemblyService")

class AssemblyService:
    def __init__(self, state_store: StateStore):
        self.state_store = state_store

    def _get_ffmpeg_exe(self) -> str:
        custom_path = "/Users/Aditya/Antigravity/backend/bin/ffmpeg"
        if os.path.exists(custom_path):
            return custom_path
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()

    async def run(self, project_id: str) -> bool:
        state = self.state_store.get_project(project_id)
        if not state:
            raise ValueError(f"Project {project_id} not found.")

        scenes = state.get("scenes", [])
        if not scenes:
            raise ValueError(f"No scenes found in project {project_id}.")

        project_dir = PROJECTS_DIR / project_id
        project_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Running Assembly stage for project {project_id}...")

        # Step 1: Stitch video and audio for each scene in isolation
        voiced_clips = []
        for idx, scene in enumerate(scenes):
            video_path = scene.get("video_path")
            audio_path = scene.get("audio_path")

            if not video_path or not os.path.exists(video_path):
                raise ValueError(f"Missing video path for scene {idx}. Run motion stage first.")
            if not audio_path or not os.path.exists(audio_path):
                raise ValueError(f"Missing audio path for scene {idx}. Run audio stage first.")

            voiced_clip = project_dir / f"scene_voiced_{idx}.mp4"
            await self._stitch_scene_media(Path(video_path), Path(audio_path), voiced_clip)
            voiced_clips.append(voiced_clip)

        # Step 2: Concat voiced clips into a single master narration video
        concat_txt_path = project_dir / "concat_list.txt"
        with open(concat_txt_path, "w", encoding="utf-8") as f:
            for clip in voiced_clips:
                # Use relative name to avoid path issues
                f.write(f"file '{clip.name}'\n")

        merged_narration = project_dir / "merged_narration.mp4"
        await self._concat_videos(concat_txt_path, merged_narration, project_dir)

        # Step 3: Create global subtitles SRT file by offsetting scene SRTs
        global_srt_path = project_dir / "captions.srt"
        self._merge_scene_srts(scenes, global_srt_path)

        # Step 4: Check if music is present and assemble the final video (music + captions)
        music_path = state.get("music_path")
        final_video_path = project_dir / "final_output.mp4"

        # Check if the music file actually exists
        if music_path and not os.path.exists(music_path):
            logger.warning(f"Background music path set to {music_path} but file does not exist. Proceeding without music.")
            music_path = None

        if music_path:
            await self._mix_music_and_burn_captions(
                merged_narration,
                Path(music_path),
                global_srt_path.with_suffix(".ass"),
                final_video_path,
                project_dir
            )
        else:
            await self._burn_captions_only(
                merged_narration,
                global_srt_path.with_suffix(".ass"),
                final_video_path,
                project_dir
            )

        # Step 5: Extract a thumbnail
        thumbnail_path = project_dir / "thumbnail.jpg"
        await self._extract_thumbnail(final_video_path, thumbnail_path)

        # Clean up temporary files
        try:
            if os.path.exists(concat_txt_path):
                os.remove(concat_txt_path)
            if os.path.exists(merged_narration):
                os.remove(merged_narration)
            for clip in voiced_clips:
                if os.path.exists(clip):
                    os.remove(clip)
        except Exception as e:
            logger.warning(f"Error clean up temporary assembly files: {e}")

        # Update project state
        state["final_video_path"] = str(final_video_path)
        state["final_subtitles_path"] = str(global_srt_path)
        state["thumbnail_path"] = str(thumbnail_path)
        state["stage_status"]["assembly"] = "completed"
        state["status"] = "completed"
        state["current_stage"] = "completed"
        self.state_store.update_project(project_id, state)

        logger.info(f"Assembly completed successfully for project {project_id}.")
        return True

    async def _stitch_scene_media(self, video: Path, audio: Path, output: Path):
        ffmpeg_exe = self._get_ffmpeg_exe()
        # Combines silent video and audio into a single voiced mp4
        cmd = [
            ffmpeg_exe, "-y",
            "-i", str(video),
            "-i", str(audio),
            "-c:v", "copy",
            "-c:a", "aac",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-shortest",
            str(output)
        ]
        process = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        _, stderr = await process.communicate()
        if process.returncode != 0:
            raise RuntimeError(f"Failed to stitch scene media: {stderr.decode()}")

    async def _concat_videos(self, concat_txt: Path, output: Path, working_dir: Path):
        ffmpeg_exe = self._get_ffmpeg_exe()
        cmd = [
            ffmpeg_exe, "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", concat_txt.name,
            "-c", "copy",
            output.name
        ]
        process = await asyncio.create_subprocess_exec(
            *cmd, cwd=str(working_dir), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        _, stderr = await process.communicate()
        if process.returncode != 0:
            raise RuntimeError(f"Failed to concatenate videos: {stderr.decode()}")

    def _merge_scene_srts(self, scenes: list, output_srt: Path):
        output_ass = output_srt.with_suffix(".ass")
        
        global_ass_events = []
        global_srt_cues = []
        
        current_offset = 0.0
        cue_counter = 1
        
        ass_header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 1

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Montserrat ExtraBold,50,&H00FFFFFF,&H000000FF,&H80000000,&H00000000,-1,0,0,0,100,100,0,0,3,4,0,2,30,30,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

        for idx, scene in enumerate(scenes):
            srt_path = scene.get("srt_path")
            duration = scene.get("audio_duration", 5.0)
            
            if srt_path and os.path.exists(srt_path):
                with open(srt_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                
                if "[Events]" in content:
                    # Parse ASS format scene file
                    dialogue_lines = re.findall(r"^Dialogue:\s*(.*)$", content, re.MULTILINE)
                    for line in dialogue_lines:
                        parts = line.split(",", 9)
                        if len(parts) >= 10:
                            start_time_str = parts[1].strip()
                            end_time_str = parts[2].strip()
                            text = parts[9]
                            
                            def parse_ass_time(t_str):
                                h_parts = t_str.split(":")
                                h = int(h_parts[0])
                                m = int(h_parts[1])
                                s_parts = h_parts[2].split(".")
                                s = int(s_parts[0])
                                cs = int(s_parts[1])
                                return timedelta(hours=h, minutes=m, seconds=s, milliseconds=cs*10)
                                
                            start_td = parse_ass_time(start_time_str) + timedelta(seconds=current_offset)
                            end_td = parse_ass_time(end_time_str) + timedelta(seconds=current_offset)
                            
                            def format_ass_time(td):
                                total_seconds = int(td.total_seconds())
                                h = total_seconds // 3600
                                m = (total_seconds % 3600) // 60
                                s = total_seconds % 60
                                cs = int(td.microseconds / 10000)
                                return f"{h}:{m:02d}:{s:02d}.{cs:02d}"
                                
                            parts[1] = format_ass_time(start_td)
                            parts[2] = format_ass_time(end_td)
                            global_ass_events.append("Dialogue: " + ",".join(parts))
                            
                            # Clean tags for SRT
                            clean_text = re.sub(r"\{[^}]*\}", "", text).strip()
                            if clean_text:
                                def format_srt_time(td):
                                    total_seconds = int(td.total_seconds())
                                    h = total_seconds // 3600
                                    m = (total_seconds % 3600) // 60
                                    s = total_seconds % 60
                                    ms = int(td.microseconds / 1000)
                                    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
                                srt_cue = f"{cue_counter}\n{format_srt_time(start_td)} --> {format_srt_time(end_td)}\n{clean_text}\n"
                                global_srt_cues.append(srt_cue)
                                cue_counter += 1
                else:
                    # Parse standard SRT format scene file
                    cues = re.findall(r"(\d+)\s*\n(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})\s*\n(.*?)(?=\n\d+\s*\n|\n*$)", content + "\n\n", re.DOTALL)
                    for cue in cues:
                        start_time_str = cue[1].strip()
                        end_time_str = cue[2].strip()
                        text = cue[3].strip()
                        
                        def parse_srt_time(t_str):
                            parts = t_str.split(':')
                            h, m = int(parts[0]), int(parts[1])
                            s, ms = parts[2].split(',')
                            return timedelta(hours=h, minutes=m, seconds=int(s), milliseconds=int(ms))
                            
                        start_td = parse_srt_time(start_time_str) + timedelta(seconds=current_offset)
                        end_td = parse_srt_time(end_time_str) + timedelta(seconds=current_offset)
                        
                        def format_srt_time(td):
                            total_seconds = int(td.total_seconds())
                            h = total_seconds // 3600
                            m = (total_seconds % 3600) // 60
                            s = total_seconds % 60
                            ms = int(td.microseconds / 1000)
                            return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
                            
                        def format_ass_time(td):
                            total_seconds = int(td.total_seconds())
                            h = total_seconds // 3600
                            m = (total_seconds % 3600) // 60
                            s = total_seconds % 60
                            cs = int(td.microseconds / 10000)
                            return f"{h}:{m:02d}:{s:02d}.{cs:02d}"
                            
                        srt_cue = f"{cue_counter}\n{format_srt_time(start_td)} --> {format_srt_time(end_td)}\n{text}\n"
                        global_srt_cues.append(srt_cue)
                        cue_counter += 1
                        
                        ass_line = f"Dialogue: 0,{format_ass_time(start_td)},{format_ass_time(end_td)},Default,,0,0,0,,{text}"
                        global_ass_events.append(ass_line)
                        
            current_offset += duration
            
        with open(output_ass, "w", encoding="utf-8") as f:
            f.write(ass_header + "\n".join(global_ass_events))
            
        with open(output_srt, "w", encoding="utf-8") as f:
            f.write("\n".join(global_srt_cues))

    def _offset_srt_content(self, srt_content: str, offset_seconds: float, start_index: int) -> str:
        def parse_time(t_str):
            parts = t_str.split(':')
            h, m = int(parts[0]), int(parts[1])
            s, ms = parts[2].split(',')
            return timedelta(hours=h, minutes=m, seconds=int(s), milliseconds=int(ms))

        def format_time(td):
            total_seconds = int(td.total_seconds())
            h = total_seconds // 3600
            m = (total_seconds % 3600) // 60
            s = total_seconds % 60
            ms = int(td.microseconds / 1000)
            return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

        lines = srt_content.split('\n')
        new_lines = []
        cue_idx = start_index
        state = 1

        for line in lines:
            line_stripped = line.strip()
            if not line_stripped:
                new_lines.append(line)
                state = 1
                continue

            if state == 1:
                if re.match(r"^\d+$", line_stripped):
                    new_lines.append(str(cue_idx))
                    cue_idx += 1
                    state = 2
                else:
                    new_lines.append(line)
            elif state == 2:
                match = re.match(r"(\d{2}:\d{2}:\d{2},\d{3})\s+-->\s+(\d{2}:\d{2}:\d{2},\d{3})", line_stripped)
                if match:
                    start_td = parse_time(match.group(1)) + timedelta(seconds=offset_seconds)
                    end_td = parse_time(match.group(2)) + timedelta(seconds=offset_seconds)
                    new_lines.append(f"{format_time(start_td)} --> {format_time(end_td)}")
                    state = 3
                else:
                    new_lines.append(line)
            else:
                new_lines.append(line)

        return '\n'.join(new_lines)

    async def _mix_music_and_burn_captions(self, video: Path, music: Path, srt: Path, output: Path, working_dir: Path):
        ffmpeg_exe = self._get_ffmpeg_exe()
        # Uses filter_complex to mix looping ducked audio and burn subtitles relative to workdir
        # Fontsize style is Alignment 10 (center of screen vertical/horizontal)
        cmd = [
            ffmpeg_exe, "-y",
            "-i", video.name,
            "-i", str(music),
            "-filter_complex",
            f"[0:v]subtitles=filename={srt.name}[v];"
            f"[1:a]aloop=loop=-1:size=2e9,volume=-18dB[bg];"
            f"[0:a][bg]amix=inputs=2:duration=first[a]",
            "-map", "[v]",
            "-map", "[a]",
            "-c:v", "libx264",
            "-c:a", "aac",
            "-pix_fmt", "yuv420p",
            output.name
        ]
        process = await asyncio.create_subprocess_exec(
            *cmd, cwd=str(working_dir), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        _, stderr = await process.communicate()
        if process.returncode != 0:
            raise RuntimeError(f"Failed to mix music and burn captions: {stderr.decode()}")

    async def _burn_captions_only(self, video: Path, srt: Path, output: Path, working_dir: Path):
        ffmpeg_exe = self._get_ffmpeg_exe()
        cmd = [
            ffmpeg_exe, "-y",
            "-i", video.name,
            "-vf", f"subtitles=filename={srt.name}",
            "-c:v", "libx264",
            "-c:a", "aac",
            "-pix_fmt", "yuv420p",
            output.name
        ]
        process = await asyncio.create_subprocess_exec(
            *cmd, cwd=str(working_dir), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        _, stderr = await process.communicate()
        if process.returncode != 0:
            raise RuntimeError(f"Failed to burn captions: {stderr.decode()}")

    async def _extract_thumbnail(self, video: Path, output: Path):
        ffmpeg_exe = self._get_ffmpeg_exe()
        cmd = [
            ffmpeg_exe, "-y",
            "-ss", "00:00:02",
            "-i", str(video),
            "-vframes", "1",
            "-q:v", "2",
            str(output)
        ]
        process = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        _, stderr = await process.communicate()
        if process.returncode != 0:
            # Fallback to extracting at 00:00:00 if video is super short
            cmd[2] = "00:00:00"
            process = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            await process.communicate()
