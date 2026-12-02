"""New labeled release clips from the same checked beat in two exact runs."""
import math
import subprocess
import tempfile
from pathlib import Path
from reshoot import comparison, cut, playback, review
from reshoot.artifacts import digest
from reshoot.storage import sources


@sources('previous', 'current')
def build(previous, current, beat, destination, seconds=None):
    runs = [review.read(path) for path in (previous, current)]
    sides = []
    for root, report in runs:
        if not report.get('ok') or report.get('record') or report.get('mode') in ('partial-preview', 'view-preview'):
            raise ValueError('Release clips need two complete successful local runs with media.')
        evidence = comparison.evidence((root, report))
        if beat not in evidence or not evidence[beat]['frame']:
            raise ValueError('Choose the same checked story/beat ID present in both recordings.')
        choices = [video for video in playback.exports((root, report), evidence) if beat in video['beats']]
        if not choices: raise ValueError('This checked step is absent from the exported video timeline.')
        video = choices[0]
        if len(video['beats'][beat]) != 1: raise ValueError('Choose a step that appears once in the export.')
        start, end = video['beats'][beat][0]
        sides.append({'run_id': report['id'], 'binding': review.binding(root, report), 'video': video['name'],
                      'sha256': video['sha256'], 'frame_sha256': evidence[beat]['frame']['sha256'],
                      'checks': evidence[beat]['frame']['checks'], 'start': start, 'end': end})
    duration = max(side['end'] - side['start'] for side in sides) if seconds is None else seconds
    if not isinstance(duration, (int, float)) or not math.isfinite(duration) or not 0 < duration <= 30:
        raise ValueError('A release clip is at most 30 seconds. Set --seconds explicitly for a longer source step.')
    destination = Path(destination).resolve()
    if destination.exists() or any(destination.is_relative_to(root) for root, _ in runs):
        raise ValueError('Choose a new output folder outside both source runs.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='.release-') as temporary:
        from PIL import Image, ImageDraw
        stage = Path(temporary) / 'output'; stage.mkdir()
        command = ['ffmpeg', '-v', 'error', '-y']
        for (root, _), side in zip(runs, sides):
            command += ['-ss', str(side['start']), '-t', str(min(duration, side['end'] - side['start'])), '-i', str(root / side['video'])]
        for index, (label, side) in enumerate(zip(('Before', 'After'), sides)):
            image = Image.new('RGBA', (640, 400), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image); draw.rectangle((0, 0, 640, 40), fill='#111827')
            draw.text((16, 7), label + ' ' + side['run_id'][:8], font=cut.font(20), fill='white')
            file = Path(temporary) / f'label-{index}.png'; image.save(file)
            command += ['-loop', '1', '-i', str(file)]
        filters = []
        for index in (0, 1):
            filters += [f'[{index}:v]setpts=PTS-STARTPTS,fps=30,scale=640:360:force_original_aspect_ratio=decrease,pad=640:400:(ow-iw)/2:40+(360-ih)/2,tpad=stop_mode=clone:stop_duration={duration},trim=duration={duration}[side{index}]',
                        f'[side{index}][{index+2}:v]overlay=0:0:shortest=1[label{index}]']
        filters += ['[label0][label1]hstack=inputs=2,format=yuv420p[out]']
        output = stage / 'comparison.mp4'
        command += ['-filter_complex', ';'.join(filters), '-map', '[out]', '-an', '-t', str(duration), '-c:v', 'libx264', '-threads', '2', '-movflags', '+faststart', str(output)]
        try:
            subprocess.run(command, check=True, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            raise ValueError('ffmpeg took longer than 180 s to make the clip. Choose a shorter step and try again.') from None
        except subprocess.CalledProcessError as error:
            detail = (error.stderr or '').strip().splitlines()[-1:] or ['no message']
            raise ValueError(f'ffmpeg could not make the clip: {detail[0]}') from None
        manifest = {'schema_version': 1, 'kind': 'release-comparison', 'beat': beat, 'sources': sides,
                    'seconds': duration, 'audio': 'silent', 'shorter_side': 'holds its last frame',
                    'review_status': 'pending', 'scan_status': 'not_run', 'files': [{'path': output.name, 'sha256': digest(output)}]}
        review.write_json(stage / 'manifest.json', manifest)
        (stage / 'README.md').write_text('Watch comparison.mp4 to the end. Inspect captions and app text at the destination size. Run `reshoot check comparison.mp4 --review review` and inspect its sheets. This is a new silent export; source acceptance does not accept or publish it. The shorter side holds its last frame. Source references are in manifest.json.\n')
        if any(review.binding(*review.read(root)) != side['binding'] for (root, _), side in zip(runs, sides)):
            raise ValueError('A source run changed during export. Build the clip again.')
        stage.rename(destination)
    from reshoot.storage import reference
    for root, _ in runs:
        reference(root, {'kind': 'release-comparison', 'output': str(destination), 'run_ids': [side['run_id'] for side in sides]})
    return manifest


def main(args):
    build(args.previous, args.current, args.beat, args.directory, args.seconds)
    print(f'Wrote {args.directory}/comparison.mp4. Review and scan this new export before sharing; no media is accepted.')
    return 0
