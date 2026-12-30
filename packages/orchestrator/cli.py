"""Typer CLI (`shorts-studio`) driving the full MCP pipeline via Antigravity or OpenRouter."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel

from assets_mcp import catalog
from common.models import Storyboard
from common.paths import output_dir, unity_project_dir
from orchestrator.mcp_bridge import call_mcp_tool, connect_local_mcp
from orchestrator.story_writer import write_storyboard_with_openrouter

load_dotenv()
app = typer.Typer(name="shorts-studio", help="MCP-driven Unity + Blender 3D vertical shorts studio.")
console = Console()


@app.command()
def seed(
    online: bool = typer.Option(True, "--online/--no-online", help="Also download curated CC0 Poly Haven materials."),
    resolution: str = typer.Option("1k", help="Texture resolution for online downloads (1k/2k)."),
) -> None:
    """Seed the shared library with 10 procedural CC0 SFX WAVs and optional Poly Haven PBR materials."""
    async def _run() -> dict:
        async with connect_local_mcp("assets_mcp.server") as assets_sess:
            return await call_mcp_tool(
                assets_sess,
                "seed_starter_library",
                {"include_online": online, "resolution": resolution},
            )

    res = asyncio.run(_run())
    console.print(Panel.fit(f"[green]Seeded![/green]\nSFX generated: {res['sfx_count']}\nMaterials downloaded: {len(res['materials_downloaded'])}\nErrors: {len(res['errors'])}", title="Shared Library"))


@app.command("sync-unity")
def sync_unity() -> None:
    """Sync all cataloged models, PBR materials, HDRIs, and SFX WAVs to UNITY_PROJECT_PATH/Assets/SharedLibrary."""
    proj = unity_project_dir()
    if proj is None:
        console.print("[red]UNITY_PROJECT_PATH is not set in .env.[/red]")
        raise typer.Exit(1)
    count = catalog.sync_all_to_unity()
    console.print(f"[green]Synced {count} assets to {proj / 'Assets' / 'SharedLibrary'}[/green]")


@app.command("run-storyboard")
def run_storyboard(
    storyboard_path: Path = typer.Argument(..., exists=True, help="Path to storyboard.json"),
    tts: str = typer.Option("", help="TTS provider override: edge, elevenlabs, openai, kokoro, mock"),
    voice: str = typer.Option("", help="Voice ID / name override"),
    style: str = typer.Option("", help="Subtitle style: viral_yellow, cyan_science, clean_white"),
    simulate_render: bool = typer.Option(False, "--simulate-render", help="Render beat-annotated 1080x1920 preview + SFX bed without Unity."),
    raw_video: Path | None = typer.Option(None, help="Path to raw_video.mp4 exported by Unity Recorder."),
    bgm: Path | None = typer.Option(None, help="Optional background music track."),
    sfx_volume: float = typer.Option(0.42, help="Mix level for Unity/simulated SFX audio track."),
    sfx_backend: str = typer.Option("auto", help="On-demand SFX backend: auto, elevenlabs, freesound, procedural"),
) -> None:
    """Execute audio-first TTS, on-demand SFX fulfillment, ASS subtitles, and compositing."""
    sb = Storyboard.model_validate_json(storyboard_path.read_text(encoding="utf-8"))
    work_dir = output_dir() / sb.project_id
    work_dir.mkdir(parents=True, exist_ok=True)

    async def _pipeline() -> dict:
        async with connect_local_mcp("assets_mcp.server") as assets_sess:
            console.print("[cyan]0/4[/cyan] Ensuring all storyboard SFX exist (cache -> AI/CC0 -> procedural)...")
            sfx_res = await call_mcp_tool(
                assets_sess,
                "ensure_storyboard_sfx",
                {
                    "storyboard_path": str(storyboard_path.resolve()),
                    "backend": sfx_backend,
                },
            )
            console.print(
                f"    SFX ready: [bold]{sfx_res['total']}[/bold] "
                f"(cached: {sfx_res['cached']}, newly generated: {sfx_res['generated']})"
            )

        async with connect_local_mcp("media_mcp.server") as media_sess:
            console.print("[cyan]1/4[/cyan] Synthesizing voiceover & stamping beat timestamps...")
            audio_res = await call_mcp_tool(
                media_sess,
                "synthesize_storyboard_audio",
                {
                    "storyboard_path": str(storyboard_path.resolve()),
                    "provider": tts,
                    "voice": voice,
                    "out_dir": str(work_dir),
                },
            )
            timed_path = audio_res["timed_storyboard_path"]
            voiceover_wav = audio_res["voiceover_wav"]
            console.print(f"    Duration: [bold]{audio_res['total_duration_s']}s[/bold] ({audio_res['provider']})")

            console.print("[cyan]2/4[/cyan] Generating word-highlighted ASS & SRT subtitles...")
            sub_res = await call_mcp_tool(
                media_sess,
                "generate_subtitles",
                {"timed_storyboard_path": timed_path, "style": style},
            )
            ass_path = sub_res["ass_path"]

            # Copy timed storyboard into Unity StreamingAssets if configured
            proj = unity_project_dir()
            if proj is not None:
                streaming = proj / "Assets" / "StreamingAssets"
                streaming.mkdir(parents=True, exist_ok=True)
                shutil.copy2(timed_path, streaming / "current_storyboard.json")
                console.print(f"    Copied to Unity StreamingAssets: {streaming / 'current_storyboard.json'}")

            chosen_raw: Path | None = raw_video
            if simulate_render:
                console.print("[cyan]3/4[/cyan] Rendering simulated 1080x1920 preview + SFX bed via FFmpeg...")
                sim_res = await call_mcp_tool(
                    media_sess,
                    "render_simulated_video",
                    {"timed_storyboard_path": timed_path, "include_sfx": True},
                )
                chosen_raw = Path(sim_res["path"])

            if chosen_raw is None or not chosen_raw.exists():
                console.print(
                    Panel(
                        f"Timed storyboard & captions ready!\n\n"
                        f"Timed JSON: {timed_path}\n"
                        f"Voiceover : {voiceover_wav}\n"
                        f"Subtitles : {ass_path}\n\n"
                        f"Next: open Unity and run [bold]ShortsStudio > 3. Record Vertical 1080x1920 MP4[/bold],\n"
                        f"then re-run with [bold]--raw-video path/to/raw_video.mp4[/bold] (or pass [bold]--simulate-render[/bold]).",
                        title="Ready for Unity Render",
                    )
                )
                return {"timed_storyboard_path": timed_path, "ass_path": ass_path, "final_mp4": None}

            console.print("[cyan]4/4[/cyan] Compositing final 1080x1920 MP4 (speech + SFX + subtitles)...")
            final_mp4 = work_dir / "final_1080x1920.mp4"
            probe = await call_mcp_tool(
                media_sess,
                "compose_final_video",
                {
                    "raw_video_path": str(chosen_raw.resolve()),
                    "voiceover_path": voiceover_wav,
                    "subtitles_ass_path": ass_path,
                    "output_path": str(final_mp4),
                    "bgm_path": str(bgm.resolve()) if bgm else "",
                    "sfx_volume": sfx_volume,
                },
            )
            return {
                "timed_storyboard_path": timed_path,
                "ass_path": ass_path,
                "final_mp4": str(final_mp4),
                "probe": probe,
            }

    result = asyncio.run(_pipeline())
    if result.get("final_mp4"):
        p = result["probe"]
        console.print(
            Panel.fit(
                f"[green]Done![/green] {result['final_mp4']}\n"
                f"Resolution: {p['width']}x{p['height']} | Video: {p['video_codec']} | Audio: {p['audio_codec']} | Duration: {p['duration_s']}s",
                title="Shorts 3D Studio Output",
            )
        )


@app.command()
def generate(
    idea: str = typer.Argument(..., help="Video idea prompt, e.g. 'Build a bunker, air turns toxic, add fan...'"),
    model: str = typer.Option("", help="OpenRouter model override."),
    tts: str = typer.Option("edge", help="TTS provider: edge, elevenlabs, openai, kokoro, mock"),
    voice: str = typer.Option("en-US-ChristopherNeural", help="Voice name / ID"),
    simulate_render: bool = typer.Option(False, "--simulate-render", help="Render preview plate + SFX without Unity."),
) -> None:
    """Use OpenRouter to write a storyboard from an idea, then run the MCP pipeline."""
    console.print("[cyan]0/4[/cyan] Generating storyboard with OpenRouter...")
    sb = write_storyboard_with_openrouter(idea=idea, model=model or None, voice_provider=tts, voice=voice)
    proj_dir = output_dir() / sb.project_id
    proj_dir.mkdir(parents=True, exist_ok=True)
    sb_path = proj_dir / "storyboard.json"
    sb_path.write_text(sb.model_dump_json(indent=2), encoding="utf-8")
    console.print(f"    Saved storyboard: [bold]{sb_path}[/bold] ({len(sb.beats)} beats)")

    run_storyboard(
        storyboard_path=sb_path,
        tts=tts,
        voice=voice,
        style="",
        simulate_render=simulate_render,
        raw_video=None,
        bgm=None,
        sfx_volume=0.42,
    )


if __name__ == "__main__":
    app()
