# 🎙️ AI Meeting Summarizer

> Transcribes audio recordings with Whisper, identifies speakers, extracts action items with owners and deadlines, and sends a formatted summary to Slack and email — automatically after every meeting.

## What It Does
Upload a meeting recording (or pipe in a Zoom/Google Meet transcript). The agent transcribes it, figures out who said what, extracts every decision and action item, and sends everyone a formatted summary.

**Pipeline:** `Audio File → Whisper Transcription → Speaker ID → GPT-4o Analysis → Format → Email + Slack Delivery`

## Real-World Impact
- Eliminates 30–60 min of post-meeting note-taking per meeting
- No more "who was supposed to do that?" — every action item has an owner
- Works on any recording: Zoom, Google Meet, Teams, voice memos

## Tech Stack
| Tool | Role |
|------|------|
| OpenAI Whisper | Audio transcription |
| OpenAI GPT-4o | Meeting analysis + summarization |
| Slack Webhooks | Slack delivery |
| smtplib | Email delivery |

## Setup
```bash
pip install openai requests
export OPENAI_API_KEY=your_key
export SLACK_WEBHOOK_URL=your_webhook  # optional
export SMTP_USER=you@gmail.com         # optional
export SMTP_PASS=your_app_password     # optional

# With audio file
python agent.py meeting.mp3

# Demo (built-in sample transcript)
python agent.py
```

## Sample Output
```
MEETING SUMMARY — Q3 Review + Q4 Planning
Date: October 14, 2024 | Attendees: Sarah, Marcus, David, CEO

TL;DR: Team hit 87% of Q3 revenue target; Q4 plan focuses on closing
6 enterprise deals and launching mobile app by November 15.

ACTION ITEMS
1. 🔴 Marcus: Send 3 urgent contracts to CEO by 5pm today
2. 🟡 David: Create risk mitigation plan for mobile app launch by Friday
3. 🟡 CEO: Call Janet in legal about contract turnaround time
4. 🟢 Finance: 30-min budget review with Priya on Thursday
```

## Extracted Fields
- Executive summary + one-line TL;DR
- All decisions made (not just discussed)
- Action items with owner, due date, priority
- Open questions left unresolved
- Risks flagged during meeting
- Team mood and dynamics
- Notable quotes

---
**Built by Philip** | AI Agents & Automation Specialist
