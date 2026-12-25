# /// script
# requires-python = ">=3.12"
# dependencies = ["tinker==0.42.0", "tinker-cookbook==0.8.0"]
# ///
"""Drafts X posts from a spark with the human-voice tweet writer (poseljacob's
Inkling-2-Mini v5), sampled pay-per-token from its public Tinker checkpoint.

    uv run write.py "terse notes, every number, @handle and link" [-n 5] [--temp 0.76]
    uv run write.py "notes" --quote "text of the post being quoted"

Each draft prints with its flags: anything over 280 characters, an em-dash, a hashtag,
or a number, @handle or link that is not in the spark (the writer sometimes invents them).
The key comes from TINKER_API_KEY, else ~/.config/tinker/api_key.
"""
import argparse, asyncio, json, os, re
from pathlib import Path

WRITER = "tinker://480f3ca7-0631-533b-9ae8-adc357c500ed:train:0/sampler_weights/unbiased_writer_v5-rest-final"
FAM = "thinkingmachines/Inkling-2-Mini"
# Verbatim from the author's training run; the writer was tuned on exactly this prompt.
SYSTEM = (
    "Turn a short rough spark into a tweet that sounds completely like a real person typing on X. "
    "Keep it sharp, direct, and natural — never like a marketer, AI assistant, or LinkedIn post. "
    "Stay faithful to the actual point and facts in the spark without inventing numbers, models, URLs, or @handles. "
    "Hard rules: no 'not X, it's Y' antithesis, no 'The #1 reason...', 'What if you...', 'Why? Because...', "
    "'Here's how...', 'Fix:', em-dashes, or hashtags. Output only the tweet."
)
FACT = re.compile(r"https?://\S+|\b[\w-]+\.(?:com|ai|dev|io|app|so|co|sh)\b\S*|@\w+|\$?\d[\d,.]*[%xkKmMbB]?")


def flags(draft: str, source: str) -> list[str]:
    out = []
    if len(draft) > 280:
        out.append(f"{len(draft)} chars")
    if "—" in draft:
        out.append("em-dash")
    if re.search(r"(?<!\w)#\w", draft):
        out.append("hashtag")
    norm = lambda s: s.lower().rstrip(".,!?:;)")
    known = {norm(f) for f in FACT.findall(source)}
    out += [f"not in spark: {f}" for f in FACT.findall(draft) if norm(f) not in known]
    return out


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spark")
    ap.add_argument("--quote", default="", help="text of the post being quoted")
    ap.add_argument("-n", type=int, default=5, help="drafts to write (default 5)")
    ap.add_argument("--temp", type=float, default=0.76, help="sampling temperature (default 0.76, as trained)")
    ap.add_argument("--json", action="store_true", help="print drafts and flags as JSON")
    a = ap.parse_args()

    key_file = Path.home() / ".config/tinker/api_key"
    if not os.environ.get("TINKER_API_KEY") and key_file.exists():
        os.environ["TINKER_API_KEY"] = key_file.read_text().strip()

    import tinker
    from tinker import types
    from tinker_cookbook import model_info, renderers
    from tinker_cookbook.tokenizer_utils import get_tokenizer

    prompt = (f'Quote-tweeting:\n"{a.quote}"\n\n' if a.quote else "") + f"Spark: {a.spark}"
    tok = get_tokenizer(FAM)
    renderer = renderers.get_renderer(model_info.get_recommended_renderer_names(FAM)[0], tok, model_name=FAM)
    sampler = await tinker.ServiceClient().create_sampling_client(model_path=WRITER)
    res = await sampler.sample(
        prompt=renderer.build_generation_prompt(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}], effort=0.0
        ),
        num_samples=a.n,
        sampling_params=types.SamplingParams(max_tokens=240, temperature=a.temp, stop=renderer.get_stop_sequences()),
    )
    drafts = []
    for seq in res.sequences:
        text = renderers.get_text_content(renderer.parse_response(seq.tokens)[0]).strip()
        drafts.append({"text": text, "flags": flags(text, prompt)})

    if a.json:
        print(json.dumps({"prompt": prompt, "drafts": drafts}, indent=2, ensure_ascii=False))
        return
    for i, d in enumerate(drafts, 1):
        print(f"--- {i}{'  [' + '; '.join(d['flags']) + ']' if d['flags'] else ''}\n{d['text']}\n")


asyncio.run(main())
