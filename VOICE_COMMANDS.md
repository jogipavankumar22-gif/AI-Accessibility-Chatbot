# VisionMate Voice Commands & Adaptive Audio Navigation Guide

## Global Keyboard Shortcuts
- `Alt + M`: Start or stop voice command listening (Push-to-Talk)
- `Alt + R`: Repeat the last spoken announcement
- `Alt + H`: Open or close the Voice Commands Help dialog
- `Escape`: Stop speaking, stop listening, or cancel pending confirmation

## Supported Voice Commands (English, Telugu, Hindi)

### 1. Navigation & Scrolling
- `Open Home` / `Open Dashboard` / `Open AI Vision` / `Open Document Reader` / `Open Voice Assistant` / `Open History` / `Open Settings` / `Open Tools` / `Go back`
- Telugu examples: `డాష్‌బోర్డ్ తెరువు`, `సెట్టింగ్స్ తెరువు`, `వెనక్కి`
- Hindi examples: `डैशबोर्ड खोलो`, `सेटिंग्स खोलो`, `पीछे जाओ`
- Voice navigation speaks one concise, BKT-adapted overview of the destination page. Manual sidebar/keyboard navigation does not trigger spoken overviews.
- Scrolling: `Scroll down`, `Scroll up`, `Scroll to top`, `Scroll to bottom`

### 2. Camera & AI Image Assistant (`/vision`)
- `Open camera` / `కెమెరా తెరువు` / `कैमरा खोलो`
- `Capture photo` / `Take photo` / `ఫోటో తీయి` / `फोटो लो`
- `Analyze image` / `Describe image`
- `Close camera`

### 3. Smart Document Reader (`/reader`)
- `Formatted view` / `Original OCR text`
- `Copy text`
- `Summarize` / `సారాంశం` / `सारांश`
- `Translate to Telugu` / `Translate to Hindi` / `Translate to English`

### 4. Speech & Accessibility Controls
- `Read aloud` / `Pause` / `Resume` / `Stop speaking`
- `Speak faster` / `Speak slower`
- `High contrast` (toggles High Contrast Mode)

### 5. Sensitive Actions (Explicit Confirmation Required)
- `Emergency SOS` — Prompts for `"Yes"` / `"Confirm"` or `"No"` / `"Cancel"` before preparing the demo SOS alert.
- `Delete history` (on `/history`) — Prompts for `"Yes"` / `"Confirm"` or `"No"` / `"Cancel"` before deleting.

### 6. Bayesian Knowledge Tracing (BKT) Adaptive Guidance
- **Parameters**: `P(L0) = 0.20`, `P(T) = 0.15`, `P(G) = 0.20`, `P(S) = 0.10`
- **Assistance Levels**:
  - `Beginner (< 0.50)`: Detailed step-by-step hints and command examples.
  - `Intermediate (0.50 – 0.84)`: Concise confirmations and suggestions.
  - `Advanced (>= 0.85)`: Short confirmations with minimal narration.
- Users can override automatic BKT guidance in **Settings → Guidance Mode** (`Adaptive`, `Detailed`, `Concise`) or reset their profile anytime.
- Microphone, transcription, network, and API errors never reduce BKT mastery scores.

## Browser Limitations
- Browser security requires user interaction to grant microphone/camera permissions and open OS file pickers.
- Screen reader live testing with NVDA/JAWS/VoiceOver should be performed in the target browser environment to verify assistive-technology announcements.
