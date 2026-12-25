---
name: x-post
description: "Writes X posts that read like a person typed them, using a human-voice tweet writer model: launch posts, quote posts, threads and replies for the user's projects, including the post that carries a premium-product-video film. Use when writing or punching up an X or Twitter post, a launch announcement, or a thread."
---

# X post

The voice comes from the writer model and the facts come from you. The writer (poseljacob's Inkling-2-Mini tweet writer v5, tuned on 619 real posts from 64 accounts) turns a **spark**, a few terse notes, into a post in a human voice: often lowercase, loose line breaks, no polish. Keep that voice. Your craft is the spark going in and the fact check coming out; rewriting a draft into clean prose puts back the assistant voice the writer was trained out of.

## The writer

`$S` is this skill's folder.

```bash
uv run $S/scripts/write.py "<spark>" [-n 5] [--quote "<quoted post>"] [--temp 0.76] [--json]
```

It samples the author's public checkpoint on Tinker, pay-per-token, about $0.0001 a draft. The key comes from `TINKER_API_KEY`, else `~/.config/tinker/api_key`. Each draft prints with its flags: over 280 characters, an em-dash, a hashtag, or a number, @handle or link that is not in the spark.

- A `402` billing error means the Tinker balance needs a top-up; tell the user.
- A not-found or permission error on the checkpoint means the author withdrew it. Tell the user; the fallback is retraining a copy on Tinker from the recipe in `reproduce/` of `rnikhilcom/Inkling-2-Mini-tweet-writer-GGUF` on Hugging Face (about $0.35).

The writer knows two shapes: an original post and a quote post. A thread or a reply is one spark per post.

## 1. Gather the facts

Read the product's own material: its README, changelog, release notes and site copy. When the post carries a premium-product-video film, the film's `STORYBOARD.md` `## Copy` and its `Source:` lines are the facts. Name the speaker, the user ("i built") or the product team ("we shipped"), because the writer guesses when the spark leaves it open.

**Done when** `posts/<slug>.md` in this workspace has a `## Facts` list where every claim, number, @handle and link carries its source, and names the speaker.

## 2. Write the sparks

One spark per post: 8–20 words of comma-separated notes that carry every number, @handle and link the post needs (the writer is trained not to invent them, so it drops what the spark lacks), a speaker cue, and a tone word (excited, annoyed, hot take, dry, dark joke). Write notes, never a finished sentence or a request like "write a tweet about": the writer rephrases a sentence instead of writing. A quote post puts the quoted post's text in `--quote`.

> launching mergeq today, merge queue for small teams, cut our CI wait from 40 min to 6, free under 5 devs, mergeq.dev, excited

**Done when** `## Sparks` holds a spark for each planned post, each carrying every fact its post should claim and only facts from `## Facts`.

## 3. Draft

Run the writer with `-n 5` on each spark. When all five drafts miss the point, the spark is the problem: add the missing fact or sharpen the tone word and run it again, rather than editing a weak draft into shape.

**Done when** every spark has a batch with at least one draft that carries no flags and lands the point.

## 4. Pick and fact-check

Pick one or two drafts per post and check every line against `## Facts`. The flags catch numbers, handles and links; read for what they miss: an invented detail, the wrong speaker ("we launched" from a user), a claim stretched past its source. Fix each with the smallest edit in the draft's own register, keeping its casing, line breaks and looseness.

**Done when** every picked draft carries no flags, every claim in it traces to `## Facts`, and the speaker is right.

## 5. Deliver

Write `## Posts` in `posts/<slug>.md`: each post's final text in order, with its attachment (for a film, the release take's mp4 from `out/r<N>/`). Give the user the posts ready to paste; the user publishes them.

**Done when** `## Posts` holds every planned post with its attachment, and the reply carries the same text.
