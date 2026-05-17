"""
AI Meeting Summarizer Agent
============================
Transcribes audio/video recordings using Whisper, extracts structured
action items, decisions, and follow-ups using GPT-4o, then sends
a formatted summary to all attendees via email/Slack.

Real-world use: Any business that runs meetings (which is all of them).
"""

import os, json
from pathlib import Path
from datetime import datetime, timedelta
from openai import OpenAI
import requests

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
SLACK_WEBHOOK = os.getenv("SLACK_WEBHOOK_URL")
SMTP_USER     = os.getenv("SMTP_USER")
SMTP_PASS     = os.getenv("SMTP_PASS")


# ── TRANSCRIPTION AGENT ───────────────────────────────────────────────────────

def transcribe_audio(audio_file_path: str) -> dict:
    """
    Transcribes meeting audio using OpenAI Whisper.
    Supports: mp3, mp4, wav, m4a, ogg, webm
    Max file size: 25MB (use chunking for longer meetings)
    """
    print(f"🎙️  Transcribing: {audio_file_path}")

    with open(audio_file_path, "rb") as audio_file:
        transcript = client.audio.transcriptions.create(
            model="whisper-1",
            file=audio_file,
            response_format="verbose_json",  # Includes timestamps + segments
            timestamp_granularities=["segment"],
        )

    return {
        "text": transcript.text,
        "duration_seconds": transcript.duration if hasattr(transcript, "duration") else None,
        "segments": transcript.segments if hasattr(transcript, "segments") else [],
        "language": transcript.language if hasattr(transcript, "language") else "en",
    }


def transcribe_from_text(raw_text: str) -> dict:
    """For testing: use pre-written transcript."""
    return {
        "text": raw_text,
        "duration_seconds": 1800,
        "segments": [],
        "language": "en",
    }


# ── SPEAKER DIARIZATION (simplified) ─────────────────────────────────────────

def identify_speakers(transcript_text: str, known_attendees: list[str]) -> str:
    """
    Uses GPT-4o to label who said what based on context.
    In production: use AssemblyAI or AWS Transcribe for true diarization.
    """
    if not known_attendees:
        return transcript_text

    prompt = f"""
The following is a meeting transcript. Based on context clues and the attendee list,
add speaker labels where you can confidently identify who is speaking.
Format: "SPEAKER_NAME: [what they said]"
If unsure, leave as-is.

Attendees: {', '.join(known_attendees)}

Transcript:
{transcript_text[:3000]}
"""
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=1500,
    )
    return response.choices[0].message.content


# ── MEETING ANALYZER ──────────────────────────────────────────────────────────

def analyze_meeting(transcript_text: str, meeting_context: dict) -> dict:
    """
    Extracts: summary, decisions, action items, risks, follow-ups.
    Returns structured JSON ready to send or store.
    """
    prompt = f"""
You are an expert executive assistant. Analyze this meeting transcript and extract structured information.

Meeting Context:
- Title: {meeting_context.get('title', 'Team Meeting')}
- Date: {meeting_context.get('date', datetime.now().strftime('%B %d, %Y'))}
- Attendees: {', '.join(meeting_context.get('attendees', []))}
- Duration: ~{meeting_context.get('duration_minutes', 30)} minutes

Transcript:
{transcript_text[:6000]}

Return a JSON object with these exact keys:
{{
  "one_line_summary": "Single sentence: what this meeting was about",
  "executive_summary": "3-4 sentence paragraph covering the main discussion",
  "key_decisions": ["Decision 1", "Decision 2", ...],
  "action_items": [
    {{"task": "task description", "owner": "person name or Unknown", "due_date": "date or 'ASAP'", "priority": "high/medium/low"}},
    ...
  ],
  "open_questions": ["Unresolved question 1", ...],
  "risks_flagged": ["Risk or concern mentioned", ...],
  "next_meeting": "When is the next meeting, if mentioned",
  "mood_and_dynamics": "Brief note on team energy, conflicts, enthusiasm level",
  "key_quotes": ["Notable quote 1", "Notable quote 2"]
}}
"""
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        max_tokens=1500,
    )
    return json.loads(response.choices[0].message.content)


# ── FORMATTER ─────────────────────────────────────────────────────────────────

def format_summary_email(analysis: dict, meeting_context: dict) -> str:
    """Formats the analysis into a clean email body."""
    date       = meeting_context.get("date", datetime.now().strftime("%B %d, %Y"))
    title      = meeting_context.get("title", "Meeting")
    attendees  = ", ".join(meeting_context.get("attendees", []))

    lines = [
        f"MEETING SUMMARY — {title}",
        f"Date: {date} | Attendees: {attendees}",
        "=" * 60,
        "",
        "TL;DR",
        analysis.get("one_line_summary", ""),
        "",
        "SUMMARY",
        analysis.get("executive_summary", ""),
        "",
    ]

    decisions = analysis.get("key_decisions", [])
    if decisions:
        lines += ["DECISIONS MADE", *[f"  ✓ {d}" for d in decisions], ""]

    action_items = analysis.get("action_items", [])
    if action_items:
        lines.append("ACTION ITEMS")
        for i, item in enumerate(action_items, 1):
            priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(item.get("priority", "medium"), "🟡")
            lines.append(f"  {i}. {priority_emoji} {item['task']}")
            lines.append(f"     Owner: {item.get('owner', 'TBD')} | Due: {item.get('due_date', 'TBD')}")
        lines.append("")

    open_questions = analysis.get("open_questions", [])
    if open_questions:
        lines += ["OPEN QUESTIONS", *[f"  ? {q}" for q in open_questions], ""]

    risks = analysis.get("risks_flagged", [])
    if risks:
        lines += ["RISKS & CONCERNS", *[f"  ⚠ {r}" for r in risks], ""]

    if analysis.get("next_meeting"):
        lines += [f"NEXT MEETING: {analysis['next_meeting']}", ""]

    lines += [
        "─" * 60,
        "Generated by AI Meeting Summarizer | philip-ai-agents.com",
    ]

    return "\n".join(lines)


def format_slack_message(analysis: dict, meeting_context: dict) -> dict:
    """Formats summary for Slack webhook."""
    action_items_text = "\n".join([
        f"• {item['task']} — *{item.get('owner', 'TBD')}* (due: {item.get('due_date', 'TBD')})"
        for item in analysis.get("action_items", [])[:5]
    ])

    return {
        "text": f"📋 Meeting Summary: *{meeting_context.get('title', 'Meeting')}*",
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": f"📋 {meeting_context.get('title', 'Meeting')} — Summary"}},
            {"type": "section", "text": {"type": "mrkdwn", "text": f"*TL;DR:* {analysis.get('one_line_summary', '')}"}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn", "text": f"*Action Items:*\n{action_items_text or 'None identified'}"}},
            {"type": "context", "elements": [{"type": "mrkdwn", "text": f"Attendees: {', '.join(meeting_context.get('attendees', []))}"}]},
        ]
    }


# ── DELIVERY AGENTS ───────────────────────────────────────────────────────────

def send_to_slack(analysis: dict, meeting_context: dict) -> bool:
    """Sends formatted summary to Slack channel via webhook."""
    if not SLACK_WEBHOOK:
        print("⚠️  No Slack webhook configured")
        return False

    payload = format_slack_message(analysis, meeting_context)
    r = requests.post(SLACK_WEBHOOK, json=payload)
    if r.ok:
        print("✅ Summary sent to Slack")
        return True
    else:
        print(f"❌ Slack error: {r.text}")
        return False


# ── ORCHESTRATOR ──────────────────────────────────────────────────────────────

def process_meeting(
    audio_file: str = None,
    raw_transcript: str = None,
    meeting_context: dict = None,
    send_slack: bool = False,
    save_json: bool = True,
) -> dict:
    """
    Full pipeline:
    audio/transcript → transcribe → analyze → format → deliver
    """
    ctx = meeting_context or {}

    # Step 1: Transcribe
    if audio_file:
        transcript_data = transcribe_audio(audio_file)
    elif raw_transcript:
        transcript_data = transcribe_from_text(raw_transcript)
    else:
        raise ValueError("Provide either audio_file or raw_transcript")

    text = transcript_data["text"]
    print(f"✅ Transcription complete ({len(text.split())} words)")

    # Step 2: Speaker diarization
    attendees = ctx.get("attendees", [])
    if attendees:
        text = identify_speakers(text, attendees)

    # Step 3: Analyze
    print("🧠 Analyzing meeting...")
    analysis = analyze_meeting(text, ctx)

    # Step 4: Format
    email_summary = format_summary_email(analysis, ctx)

    # Step 5: Deliver
    if send_slack:
        send_to_slack(analysis, ctx)

    # Step 6: Save
    result = {
        "meeting_context": ctx,
        "transcript":      text,
        "analysis":        analysis,
        "email_summary":   email_summary,
        "processed_at":    datetime.now().isoformat(),
    }

    if save_json:
        filename = f"meeting_summary_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
        with open(filename, "w") as f:
            json.dump(result, f, indent=2)
        print(f"💾 Saved to {filename}")

    print("\n" + "═" * 60)
    print(email_summary)
    return result


# ── DEMO RUN ──────────────────────────────────────────────────────────────────

SAMPLE_TRANSCRIPT = """
So let's get started. Thanks everyone for joining. We've got about 30 minutes today.

I wanted to cover three things: Q3 performance, the new product launch timeline, and the budget issue Marcus raised last week.

On Q3 — we hit 87% of our revenue target. Not where we wanted to be but Sarah's team actually brought in 3 new enterprise accounts last week which is huge. That puts us at roughly $2.1M for the quarter.

Yeah and I want to flag that the enterprise pipeline is looking strong for Q4. We have 6 deals in final stages. I'm confident we can close at least 4 of them.

Good. So what do we need to close those? What's blocking us?

Honestly the main thing is the proposal turnaround time. Legal is taking 8-10 days to review contracts. We need to get that down to 3.

Okay I'll talk to Janet in legal. Can you send me the 3 most urgent contracts by end of day Marcus?

Will do. I'll send them over by 5pm.

On the product side — David where are we on the mobile app launch?

We're targeting November 15th. The main risk is the API integration with Stripe. Our engineer Ahmed is working on it but he flagged a potential delay last Friday. If that slips we're looking at pushing to December 1st.

What's the probability of the delay?

Ahmed said 40% chance of a 2-week slip. I'd recommend we plan for November 15 but have a contingency ready.

Let's do that. David please put together a risk mitigation plan by next Friday. And let's schedule a check-in with Ahmed this week.

Will do.

Last thing — budget. We're overspending on cloud infrastructure. We're $40k over budget this quarter.

I've already identified the main cause — we have 3 servers running that aren't being used. I can shut those down today which will save about $8k monthly going forward.

Do it. What about the remaining gap?

I'll need to review the full cost breakdown with finance. Can we set up a 30-minute call with Priya in finance?

Yes, let's do Thursday. I'll send a calendar invite.

Great. Anything else? No? Okay, same time next week. Thanks everyone.
"""

if __name__ == "__main__":
    context = {
        "title":            "Q3 Review + Q4 Planning",
        "date":             "October 14, 2024",
        "attendees":        ["Sarah (VP Sales)", "Marcus (Head of Marketing)", "David (Product)", "CEO"],
        "duration_minutes": 30,
    }

    result = process_meeting(
        raw_transcript=SAMPLE_TRANSCRIPT,
        meeting_context=context,
        send_slack=False,
        save_json=True,
    )
