export const AUTO_LISTEN_UTTERANCE_MS = 3000;

export const ROUTE_TITLES = {
  '/': 'Home',
  '/dashboard': 'Dashboard',
  '/vision': 'AI Image Assistant',
  '/reader': 'Smart Document Reader',
  '/voice': 'Voice Assistant',
  '/history': 'Conversation History',
  '/settings': 'Accessibility Settings',
  '/tools': 'Additional Accessibility Tools',
};

export const ACTION_SPEC = {
  navigate: { skillId: 'basic_navigation', requiresConfirmation: false },
  scroll: { skillId: 'basic_navigation', requiresConfirmation: false },
  open_camera: { skillId: 'camera_operation', requiresConfirmation: false, route: '/vision' },
  capture_photo: { skillId: 'image_capture', requiresConfirmation: false, route: '/vision' },
  close_camera: { skillId: 'camera_operation', requiresConfirmation: false, route: '/vision' },
  analyze_image: { skillId: 'image_capture', requiresConfirmation: false, route: '/vision' },
  switch_view: { skillId: 'document_reading', requiresConfirmation: false, route: '/reader' },
  copy_text: { skillId: 'document_reading', requiresConfirmation: false, route: '/reader' },
  summarize_document: { skillId: 'summarization', requiresConfirmation: false },
  translate_text: { skillId: 'translation', requiresConfirmation: false },
  read_aloud: { skillId: 'speech_controls', requiresConfirmation: false },
  pause_speech: { skillId: 'speech_controls', requiresConfirmation: false },
  resume_speech: { skillId: 'speech_controls', requiresConfirmation: false },
  stop_speech: { skillId: 'speech_controls', requiresConfirmation: false },
  set_speech_speed: { skillId: 'speech_controls', requiresConfirmation: false },
  update_accessibility: { skillId: 'accessibility_settings', requiresConfirmation: false },
  repeat_announcement: { skillId: 'speech_controls', requiresConfirmation: false },
  help_commands: { skillId: 'basic_navigation', requiresConfirmation: false },
  cancel_action: { skillId: 'basic_navigation', requiresConfirmation: false },
  confirm_action: { skillId: 'basic_navigation', requiresConfirmation: false },
  trigger_sos: { skillId: 'basic_navigation', requiresConfirmation: true, route: '/tools' },
  delete_history: { skillId: 'history_navigation', requiresConfirmation: true, route: '/history' },
  ask_question: { skillId: 'voice_questions', requiresConfirmation: false },
  read_results: { skillId: 'speech_controls', requiresConfirmation: false },
  read_error: { skillId: 'speech_controls', requiresConfirmation: false },
};

export const HELP_COMMAND_LIST = [
  { command: 'Open Dashboard / AI Vision / Document Reader / Settings / History / Tools / Go back', description: 'Navigate to any page with a spoken overview' },
  { command: 'Open account settings / Open security settings / Change password', description: 'Go to Account & Security in Settings. VisionMate never reads or submits passwords by voice.' },
  { command: 'Scroll down / Scroll up / Scroll to top', description: 'Scroll the main content area' },
  { command: 'Open camera / Capture photo / Analyze image', description: 'Control camera and image analysis' },
  { command: 'Formatted view / Original OCR text / Summarize / Translate to Telugu or Hindi', description: 'Control Smart Document Reader' },
  { command: 'Read aloud / Read results / Pause / Resume / Stop speaking / Speak faster or slower', description: 'Control feature-specific voice playback' },
  { command: 'Repeat / Help / Cancel', description: 'Audio navigation helpers' },
  { command: 'Emergency SOS (requires confirmation)', description: 'Prepare SOS alert with confirmation' },
];
