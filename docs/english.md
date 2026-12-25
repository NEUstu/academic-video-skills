# Academic Video Skills

Four independent Codex skills for making research explainers and educational videos. [中文说明](../README.md) · [PCA sample](pca.mp4) · [Subtitles](pca.srt)

| Skill | Use it for |
|---|---|
| [academic-video](../skills/academic-video/SKILL.md) | Read a paper, locate model code, bind CSV results to charts and captions, and animate mathematics with Manim or 3D geometry with Three.js. |
| [humanities-video](../skills/humanities-video/SKILL.md) | Build a short documentary around a human choice and a recurring object. |
| [tech-explainer-video](../skills/tech-explainer-video/SKILL.md) | Explain a technical mechanism with an observable example or numerical simulation. |
| [research-showcase-video](../skills/research-showcase-video/SKILL.md) | Present a project, baseline, result and limitation for a talk or competition. |

Clone the repository, use a Python 3.11+ virtual environment and run these commands from the root.

~~~sh
python tools/install.py
python -m pip install -r requirements.txt
python tools/doctor.py
python skills/academic-video/scripts/pca.py --seed 42 --out work/example
~~~

The installer copies files to the Codex skills directory and refuses to replace existing folders. Restart Codex or open a fresh session. The demo is in Chinese and needs a CJK font. Supply a font file with --font if required. The basic example uses a fixed-seed sample of 112 simulated points. It creates a silent preview, SRT, shot images, analysis and decode report. For the 3D version see the [engine guide](../skills/academic-video/references/engines.md).

Try this request in Codex.

> $academic-video Make a 90-second English research explainer using paper.pdf, model.py and results.csv. Trace claims back to the original pages and code. Use the same test split for every comparison. Distinguish simulated examples from measured outcomes. Render the MP4 and supply a reproducible project, captions and an evidence table.

Codex interprets the sources and authors a project-specific plan. The bundled programs index them locally, check references and render the plan. The indexer does not run the submitted model. Review the underlying claims and all visuals before release. Indexes and intermediate files may contain private research data.
