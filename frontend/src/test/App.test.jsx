import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { AccessibilityProvider } from '../context/AccessibilityContext';
import { AudioNavigationProvider, useAudioNavigation } from '../context/AudioNavigationContext';
import { AuthProvider } from '../context/AuthContext';
import { AppRoutes } from '../App';
import { Layout } from '../components/Layout';
import { SpeechControls } from '../components/SpeechControls';
import { api, extractErrorMessage } from '../services/api';
import { globalSpeechManager } from '../services/globalSpeechManager';
import { AUTO_LISTEN_UTTERANCE_MS } from '../services/actionRegistry';

const TEST_USER = {
  token: 'test-token',
  userId: 'test-user',
  email: 'student@example.com',
  name: 'student',
};

function renderWithRouter(initialPath = '/', initialUser = TEST_USER) {
  return render(
    <AuthProvider initialUser={initialUser}>
      <AccessibilityProvider>
        <MemoryRouter initialEntries={[initialPath]}>
          <AppRoutes />
        </MemoryRouter>
      </AccessibilityProvider>
    </AuthProvider>
  );
}

describe('VisionMate Frontend', () => {
  it('renders Landing Page with Get Started link', () => {
    renderWithRouter('/');
    expect(screen.getByRole('heading', { name: /VisionMate/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Get Started/i })).toBeInTheDocument();
  });

  it('renders AI Image Assistant page with upload and camera controls', () => {
    renderWithRouter('/vision');
    expect(screen.getByRole('heading', { name: /AI Image Assistant/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Use Camera/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Analyze Image/i })).toBeDisabled();
  });

  it('renders Smart Document Reader empty state', () => {
    renderWithRouter('/reader');
    expect(screen.getByRole('heading', { name: /Smart Document Reader/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/Upload document or image for OCR/i)).toBeInTheDocument();
  });

  it('renders Voice Assistant with microphone button', () => {
    renderWithRouter('/voice');
    expect(screen.getByRole('heading', { name: /Voice Assistant/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Start voice recording/i })).toBeInTheDocument();
  });

  it('toggles High Contrast Mode in Accessibility Settings', async () => {
    const user = userEvent.setup();
    renderWithRouter('/settings');
    const toggle = screen.getByRole('switch', { name: /High Contrast Mode/i });
    await user.click(toggle);
    expect(document.documentElement.getAttribute('data-high-contrast')).toBe('true');
  });

  it('renders Additional Tools including Emergency SOS', () => {
    renderWithRouter('/tools');
    expect(screen.getByRole('heading', { name: /Smart Currency Reader/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Trigger Emergency SOS/i })).toBeInTheDocument();
  });

  it('renders SpeechControls with Read Aloud, playback states, and speech speed selector', async () => {
    const user = userEvent.setup();
    const speak = vi.fn();
    const pause = vi.fn();
    const resume = vi.fn();
    const stop = vi.fn();
    const setSpeed = vi.fn();

    const { rerender } = render(
      <SpeechControls
        text="Sample AI response"
        speech={{ status: 'idle', activeText: '', speed: 1.0, setSpeed, speak, pause, resume, stop }}
        language="en"
      />
    );

    await user.click(screen.getByRole('button', { name: /Read Aloud/i }));
    expect(speak).toHaveBeenCalledWith('Sample AI response', 'en');

    await user.selectOptions(screen.getByLabelText(/Speech speed/i), '1.25');
    expect(setSpeed).toHaveBeenCalledWith(1.25);

    rerender(
      <SpeechControls
        text="Sample AI response"
        speech={{ status: 'playing', activeText: 'Sample AI response', speed: 1.25, setSpeed, speak, pause, resume, stop }}
        language="en"
      />
    );
    expect(screen.getByRole('button', { name: /Pause speech/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Stop speech/i })).toBeInTheDocument();

    rerender(
      <SpeechControls
        text="Sample AI response"
        speech={{ status: 'paused', activeText: 'Sample AI response', speed: 1.25, setSpeed, speak, pause, resume, stop }}
        language="en"
      />
    );
    expect(screen.getByRole('button', { name: /Resume speech/i })).toBeInTheDocument();
  });

  it('switches between Formatted View and Original OCR Text without re-running OCR and supports copying', async () => {
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText },
      configurable: true,
    });
    URL.createObjectURL = vi.fn(() => 'blob:mock-preview');
    URL.revokeObjectURL = vi.fn();

    const extractSpy = vi.spyOn(api, 'extractOCR').mockResolvedValue({
      document_id: 'doc-123',
      filename: 'receipt.png',
      extracted_text: 'Payment Status: Payment Successful\nPayment ID: PAY999\nTotal Amount: Rs. 500',
      simple_explanation: 'Your payment of 500 rupees succeeded.',
      important_information: {
        prices: ['Rs. 500'],
        expiry_dates: [],
        dates: [],
        product_names: [],
        key_instructions: [],
      },
      formatted_document: {
        document_type: 'payment_receipt',
        title: 'Fee Payment Receipt',
        status_badge: 'Payment Successful',
        highlights: [{ label: 'Payment ID', value: 'PAY999' }],
        fields: [{ label: 'Total Amount', value: 'Rs. 500' }],
        sections: [],
        notes: ['Keep this receipt for records.'],
        unclear_notice: null,
      },
      uncertainty_notice: 'Verify critical details.',
    });

    renderWithRouter('/reader');
    const fileInput = screen.getByLabelText(/Upload document or image for OCR/i);
    const file = new File(['dummy'], 'receipt.png', { type: 'image/png' });
    await user.upload(fileInput, file);

    await waitFor(() => {
      expect(screen.getByText('Fee Payment Receipt')).toBeInTheDocument();
    });

    // Formatted View is active by default
    expect(screen.getByRole('tab', { name: /Formatted View/i })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('PAY999')).toBeInTheDocument();

    // Copy Formatted Text
    await user.click(screen.getByRole('button', { name: /Copy Formatted Text/i }));
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining('Payment ID: PAY999'));

    // Switch to Original OCR Text without calling extractOCR again
    await user.click(screen.getByRole('tab', { name: /Original OCR Text/i }));
    expect(screen.getByRole('tab', { name: /Original OCR Text/i })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText(/Payment Status: Payment Successful/)).toBeInTheDocument();
    expect(extractSpy).toHaveBeenCalledTimes(1);

    // Copy Original Text
    await user.click(screen.getByRole('button', { name: /Copy Original Text/i }));
    expect(writeText).toHaveBeenCalledWith(
      'Payment Status: Payment Successful\nPayment ID: PAY999\nTotal Amount: Rs. 500'
    );

    extractSpy.mockRestore();
  });

  it('shows separate Gemini and Speech-to-Text warnings on Dashboard and hides them when both are configured', async () => {
    const healthSpy = vi.spyOn(api, 'getHealth').mockResolvedValue({
      status: 'ok',
      gemini_configured: false,
      gemini_model: 'gemini-3.8-flash',
      whisper_configured: false,
      speech_to_text_available: false,
      database_mode: 'memory',
      database_connected: false,
    });
    const histSpy = vi.spyOn(api, 'getHistory').mockResolvedValue({
      conversations: [],
      analyzed_images: [],
      documents: [],
    });

    const { unmount } = renderWithRouter('/dashboard');
    await waitFor(() => {
      expect(screen.getByText('Gemini API Key Not Configured')).toBeInTheDocument();
      expect(screen.getByText('Speech-to-Text Not Configured')).toBeInTheDocument();
    });
    expect(screen.queryByText('Groq API Key Not Configured')).not.toBeInTheDocument();
    unmount();

    healthSpy.mockResolvedValue({
      status: 'ok',
      gemini_configured: true,
      gemini_model: 'gemini-3.8-flash',
      whisper_configured: true,
      speech_to_text_available: true,
      database_mode: 'memory',
      database_connected: false,
    });

    renderWithRouter('/dashboard');
    await waitFor(() => {
      expect(screen.getByText(/Gemini Ready \(gemini-3\.8-flash\)/i)).toBeInTheDocument();
      expect(screen.getByText(/Whisper Ready/i)).toBeInTheDocument();
    });
    expect(screen.queryByText('Gemini API Key Not Configured')).not.toBeInTheDocument();
    expect(screen.queryByText('Speech-to-Text Not Configured')).not.toBeInTheDocument();
    expect(screen.queryByText('Groq API Key Not Configured')).not.toBeInTheDocument();

    healthSpy.mockRestore();
    histSpy.mockRestore();
  });

  it('configures Emergency SOS inputs against autofill and validates contact details', async () => {
    const user = userEvent.setup();
    renderWithRouter('/settings');

    const nameInput = screen.getByLabelText(/Contact Name/i);
    const phoneInput = screen.getByLabelText(/Contact Phone/i);

    expect(nameInput).toHaveAttribute('name', 'emergencyContactName');
    expect(nameInput).toHaveAttribute('autocomplete', 'off');
    expect(phoneInput).toHaveAttribute('name', 'emergencyContactPhone');
    expect(phoneInput).toHaveAttribute('autocomplete', 'off');

    await user.type(nameInput, 'A');
    expect(screen.getByText(/Contact name must be at least 2 characters/i)).toBeInTheDocument();

    await user.type(phoneInput, '123');
    expect(screen.getByText(/Enter a valid phone number/i)).toBeInTheDocument();

    await user.clear(nameInput);
    await user.type(nameInput, 'Ravi Kumar');
    expect(screen.queryByText(/Contact name must be at least 2 charact/i)).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText(/Preferences saved/i)).toBeInTheDocument();
    });
  });

  it('keeps sidebar fixed with independently scrollable main content and supports collapse/expand', async () => {
    const user = userEvent.setup();
    renderWithRouter('/reader');

    const sidebar = screen.getByLabelText('Primary Navigation');
    const main = screen.getByRole('main');

    expect(sidebar).toHaveClass('vm-sidebar');
    expect(sidebar).toHaveClass('w-64');
    expect(main).toHaveClass('md:overflow-y-auto');
    expect(main).toHaveClass('md:h-full');

    await user.click(screen.getByRole('button', { name: /Collapse sidebar/i }));
    expect(sidebar).toHaveClass('w-20');

    await user.click(screen.getByRole('button', { name: /Expand sidebar/i }));
    expect(sidebar).toHaveClass('w-64');
  });

  it('extracts readable errors instead of [object Object] and translates Document Reader views with copy', async () => {
    expect(
      extractErrorMessage({
        detail: [{ loc: ['body', 'text'], msg: 'String should have at most 100000 characters' }],
      })
    ).toBe('text: String should have at most 100000 characters');
    expect(extractErrorMessage({ response: { data: { error: 'Service unavailable' } } })).toBe(
      'Service unavailable'
    );

    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText },
      configurable: true,
    });
    URL.createObjectURL = vi.fn(() => 'blob:mock-preview');
    URL.revokeObjectURL = vi.fn();

    const extractSpy = vi.spyOn(api, 'extractOCR').mockResolvedValue({
      document_id: 'doc-tr-1',
      filename: 'receipt.png',
      extracted_text: 'Payment ID: PAY100\nTotal Amount: Rs. 250',
      simple_explanation: 'Payment of 250 rupees.',
      important_information: {},
      formatted_document: {
        document_type: 'payment_receipt',
        title: 'Receipt',
        status_badge: 'Paid',
        highlights: [{ label: 'Payment ID', value: 'PAY100' }],
        fields: [{ label: 'Total Amount', value: 'Rs. 250' }],
        sections: [],
        notes: [],
        unclear_notice: null,
      },
      uncertainty_notice: 'Verify details.',
    });

    const translateSpy = vi
      .spyOn(api, 'translate')
      .mockRejectedValueOnce(new Error('Translation service is temporarily unavailable.'))
      .mockResolvedValueOnce({
        original_text: 'Receipt',
        translated_text: 'రసీదు\nPayment ID: PAY100',
        target_language: 'te',
        model: 'gemini-3.5-flash-lite',
      });

    renderWithRouter('/reader');
    const fileInput = screen.getByLabelText(/Upload document or image for OCR/i);
    await user.upload(fileInput, new File(['dummy'], 'receipt.png', { type: 'image/png' }));

    await waitFor(() => expect(screen.getByText('Receipt')).toBeInTheDocument());

    // First attempt fails cleanly (no [object Object]) and allows retry
    await user.click(screen.getByRole('button', { name: /^Translate$/i }));
    await waitFor(() => {
      expect(screen.getByText(/Translation service is temporarily unavailable/i)).toBeInTheDocument();
    });

    // Retry succeeds
    await user.click(screen.getByRole('button', { name: /^Translate$/i }));
    await waitFor(() => {
      expect(screen.getByText(/రసీదు/)).toBeInTheDocument();
    });
    expect(extractSpy).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole('button', { name: /Copy Translated Text/i }));
    expect(writeText).toHaveBeenCalledWith('రసీదు\nPayment ID: PAY100');

    extractSpy.mockRestore();
    translateSpy.mockRestore();
  });

  it('renders recoverable ErrorBoundary UI while keeping navigation sidebar intact', () => {
    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    function CrashComponent() {
      throw new Error('Simulated render failure');
    }

    render(
      <AuthProvider>
        <AccessibilityProvider>
          <MemoryRouter>
            <AudioNavigationProvider>
              <Layout>
                <CrashComponent />
              </Layout>
            </AudioNavigationProvider>
          </MemoryRouter>
        </AccessibilityProvider>
      </AuthProvider>
    );

    expect(screen.getByLabelText('Primary Navigation')).toBeInTheDocument();
    expect(screen.getByText(/Something went wrong in this view/i)).toBeInTheDocument();
    expect(screen.getByText(/Simulated render failure/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Try Again/i })).toBeInTheDocument();
    consoleSpy.mockRestore();
  });

  it('renders GlobalAudioNavBar, opens Voice Help, and displays Audio Navigation & BKT settings', async () => {
    const user = userEvent.setup();
    renderWithRouter('/settings');

    expect(screen.getByRole('region', { name: /Global Audio Navigation/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Audio Navigation & Adaptive Assistance \(BKT\)/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/Guidance Mode/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Voice Command Language/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Voice commands help/i }));
    expect(screen.getByRole('dialog', { name: /Available Voice Commands/i })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Close voice help/i }));
    expect(screen.queryByRole('dialog', { name: /Available Voice Commands/i })).not.toBeInTheDocument();
  });

  it('removes generic Read Page UI controls and prevents double-voice playback or manual-nav overviews', async () => {
    const user = userEvent.setup();
    const ttsSpy = vi.spyOn(api, 'textToSpeech').mockResolvedValue(new Blob(['audio'], { type: 'audio/mpeg' }));

    // 1. Async cancellation: only the latest speak() should survive when called rapidly
    let resolveFirst;
    ttsSpy.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveFirst = () => resolve(new Blob(['old'], { type: 'audio/mpeg' }));
        })
    );
    const firstPromise = globalSpeechManager.speak('First delayed message', 'en');
    const secondPromise = globalSpeechManager.speak('Second interrupting message', 'en');
    resolveFirst();
    await Promise.allSettled([firstPromise, secondPromise]);
    expect(globalSpeechManager.getSnapshot().activeText).toBe('Second interrupting message');
    globalSpeechManager.stop();

    // 2. Generic Read Page / Overview buttons are removed; manual sidebar click does NOT trigger TTS
    ttsSpy.mockClear();
    renderWithRouter('/settings');

    expect(screen.queryByRole('button', { name: /Read the entire page aloud/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Hear page overview/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('switch', { name: /Toggle Automatic Page Overview/i })).not.toBeInTheDocument();

    // Manual sidebar click to Dashboard must NOT trigger spoken overview
    await user.click(screen.getByRole('link', { name: /^Dashboard$/i }));
    await new Promise((r) => setTimeout(r, 120));
    expect(ttsSpy).not.toHaveBeenCalled();

    ttsSpy.mockRestore();
  });

  it('speaks a single concise overview only after voice-based navigation', async () => {
    const user = userEvent.setup();
    const intentSpy = vi.spyOn(api, 'recognizeIntent').mockResolvedValue({
      intent_id: 'navigate',
      target_feature: 'navigation',
      action: 'navigate',
      parameters: { route: '/reader', label: 'Smart Document Reader' },
      requires_confirmation: false,
      ambiguous: false,
      skill_id: 'basic_navigation',
      source: 'deterministic',
    });
    const speakSpy = vi.spyOn(globalSpeechManager, 'speak').mockResolvedValue(undefined);

    function VoiceNavTrigger() {
      const { processTranscript } = useAudioNavigation();
      return (
        <button type="button" onClick={() => processTranscript('Open Document Reader')}>
          Simulate Voice Nav
        </button>
      );
    }

    render(
      <AuthProvider initialUser={TEST_USER}>
        <AccessibilityProvider>
          <MemoryRouter initialEntries={['/dashboard']}>
            <AudioNavigationProvider>
              <VoiceNavTrigger />
              <AppRoutes />
            </AudioNavigationProvider>
          </MemoryRouter>
        </AccessibilityProvider>
      </AuthProvider>
    );

    await user.click(screen.getByRole('button', { name: /Simulate Voice Nav/i }));
    await waitFor(() => {
      expect(speakSpy).toHaveBeenCalledTimes(1);
    });
    expect(speakSpy.mock.calls[0][0]).toMatch(/Smart Document Reader/i);

    intentSpy.mockRestore();
    speakSpy.mockRestore();
  });

  it('renders Sign In and Sign Up pages matching the VisionMate auth layout and validation', async () => {
    const user = userEvent.setup();
    renderWithRouter('/login', null);

    expect(screen.getByRole('heading', { name: /Welcome Back/i })).toBeInTheDocument();
    expect(screen.getByText(/Sign in to continue to VisionMate\./i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/^Password$/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Sign In$/i })).toBeInTheDocument();

    await user.click(screen.getByRole('link', { name: /Sign Up/i }));
    expect(screen.getByRole('heading', { name: /Create an Account/i })).toBeInTheDocument();
    expect(screen.getByText(/Get started with VisionMate\./i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/^New Password$/i), '1234');
    expect(screen.getByText(/Password must be at least 8 characters\./i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/^Confirm Password$/i), '12345');
    expect(screen.getByText(/Passwords do not match\./i)).toBeInTheDocument();
  });

  it('redirects unauthenticated visitors from / to /login', () => {
    renderWithRouter('/', null);
    expect(screen.getByRole('heading', { name: /Welcome Back/i })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Get Started/i })).not.toBeInTheDocument();
  });

  it('navigates to Sign In page after successful Sign Up', async () => {
    const user = userEvent.setup();
    const signupSpy = vi.spyOn(api, 'signup').mockResolvedValue({
      token: 'tok',
      user_id: 'u-1',
      email: 'newuser@example.com',
      name: 'newuser',
    });

    renderWithRouter('/signup', null);
    await user.type(screen.getByLabelText(/Email/i), 'newuser@example.com');
    await user.type(screen.getByLabelText(/^New Password$/i), 'password123');
    await user.type(screen.getByLabelText(/^Confirm Password$/i), 'password123');
    await user.click(screen.getByRole('button', { name: /^Sign Up$/i }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Welcome Back/i })).toBeInTheDocument();
    });
    expect(screen.getByText(/Account created successfully\. Please sign in\./i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Email/i)).toHaveValue('newuser@example.com');
    signupSpy.mockRestore();
  });

  it('displays 3s auto-listening duration in Settings and matches AUTO_LISTEN_UTTERANCE_MS', () => {
    expect(AUTO_LISTEN_UTTERANCE_MS).toBe(3000);
    renderWithRouter('/settings');
    expect(screen.getByText(/Auto-stop after 3s per utterance/i)).toBeInTheDocument();
    expect(screen.queryByText(/Auto-stop after 6s per utterance/i)).not.toBeInTheDocument();
  });

  it('shows a disabled Google button when VITE_GOOGLE_CLIENT_ID is not configured', () => {
    renderWithRouter('/login', null);
    const googleButton = screen.getByRole('button', { name: /Continue with Google/i });
    expect(googleButton).toBeDisabled();
    expect(screen.getByText(/Google sign-in is not configured for this build/i)).toBeInTheDocument();
    expect(screen.getByText(/Or continue with/i)).toBeInTheDocument();
  });

  it('removes the Google button and separator from Sign Up', () => {
    renderWithRouter('/signup', null);
    expect(screen.getByRole('heading', { name: /Create an Account/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Continue with Google/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/Or continue with/i)).not.toBeInTheDocument();
  });

  it('uses the Settings heading with cards and no Google connection section', () => {
    renderWithRouter('/settings');
    expect(screen.getByRole('heading', { name: /^Settings$/i })).toBeInTheDocument();
    expect(
      screen.getByText(
        'Manage accessibility, voice, account security, and emergency preferences.'
      )
    ).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /^Accessibility$/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /^Voice & Language$/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /^Account & Security$/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /^Emergency SOS Contact$/i })).toBeInTheDocument();
    expect(screen.queryByText(/Google Sign-In/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Connect Google Account/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/Google sign-in is not configured/i)).not.toBeInTheDocument();
  });

  it('submits the Change Password form and shows the exact success message', async () => {
    const user = userEvent.setup();
    const changeSpy = vi.spyOn(api, 'changePassword').mockResolvedValue({
      success: true,
      message: 'Your password has been changed successfully. Please sign in again using your new password.',
    });

    const { unmount } = renderWithRouter('/settings');
    await user.type(screen.getByLabelText(/^Current Password$/i), 'OldPass123!');
    await user.type(screen.getByLabelText(/^New Password$/i), 'NewPass123!');
    await user.type(screen.getByLabelText(/^Confirm New Password$/i), 'NewPass123!');
    await user.click(screen.getByRole('button', { name: /^Change Password$/i }));

    await waitFor(() => {
      expect(
        screen.getByText(
          'Your password has been changed successfully. Please sign in again using your new password.'
        )
      ).toBeInTheDocument();
    });
    expect(changeSpy).toHaveBeenCalledWith({
      currentPassword: 'OldPass123!',
      newPassword: 'NewPass123!',
      confirmPassword: 'NewPass123!',
    });
    expect(screen.getByLabelText(/^Current Password$/i)).toHaveValue('');
    expect(screen.getByLabelText(/^New Password$/i)).toHaveValue('');
    unmount();
    changeSpy.mockRestore();
  });

  it('shows Google-managed security link instead of a password form for Google-only accounts', () => {
    const googleOnlyUser = {
      ...TEST_USER,
      hasPassword: false,
      authProviders: ['google'],
    };
    renderWithRouter('/settings', googleOnlyUser);
    expect(screen.getByText(/Google-managed account/i)).toBeInTheDocument();
    const link = screen.getByRole('link', { name: /Open Google Account security settings/i });
    expect(link).toHaveAttribute('href', 'https://myaccount.google.com/security');
    expect(screen.queryByLabelText(/^Current Password$/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Change Password$/i })).not.toBeInTheDocument();
  });
});
