import React, {useEffect, useRef, useState} from 'react';

export default function VoiceControls({busy, reply, onTranscript}) {
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState('');
  const recognition = useRef(null);
  const utterance = useRef(null);
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const synthesis = window.speechSynthesis;

  useEffect(() => () => {
    if (recognition.current) {
      recognition.current.onend = null;
      recognition.current.onresult = null;
      recognition.current.onerror = null;
      recognition.current.abort();
    }
    if (utterance.current) {
      utterance.current.onend = null;
      utterance.current.onerror = null;
      synthesis?.cancel();
    }
  }, [synthesis]);

  function dictate() {
    if (listening) {
      recognition.current?.stop();
      return;
    }
    setError('');
    try {
      const session = new Recognition();
      recognition.current = session;
      session.lang = 'en-IN';
      session.interimResults = false;
      session.onresult = event => {
        const transcript = event.results[event.resultIndex]?.[0]?.transcript?.trim();
        if (transcript) onTranscript(transcript);
      };
      session.onerror = event => {
        if (event.error === 'aborted') return;
        setError(event.error === 'not-allowed' ? 'Microphone permission was denied.' : 'Could not transcribe speech. Try again or type your request.');
      };
      session.onend = () => {
        recognition.current = null;
        setListening(false);
      };
      session.start();
      setListening(true);
    } catch {
      recognition.current = null;
      setError('Could not start the microphone.');
    }
  }

  function readReply() {
    if (speaking) {
      synthesis.cancel();
      utterance.current = null;
      setSpeaking(false);
      return;
    }
    setError('');
    const speech = new SpeechSynthesisUtterance(reply);
    speech.lang = 'en-IN';
    utterance.current = speech;
    speech.onend = () => {
      utterance.current = null;
      setSpeaking(false);
    };
    speech.onerror = event => {
      speech.onend();
      if (!['canceled', 'interrupted'].includes(event.error)) setError('Could not read the reply aloud.');
    };
    setSpeaking(true);
    synthesis.speak(speech);
  }

  return <div className="prompt-chips" aria-label="Voice ordering">
    <button type="button" onClick={dictate} disabled={!Recognition || speaking || (busy && !listening)}>
      {listening ? 'Stop listening' : 'Speak request'}
    </button>
    <button type="button" onClick={readReply} disabled={!synthesis || !reply || listening || (busy && !speaking)}>
      {speaking ? 'Stop reading' : 'Read reply aloud'}
    </button>
    <span>{Recognition ? 'Review the transcript before sending.' : 'Voice input is unavailable in this browser.'}</span>
    {error && <p role="alert">{error}</p>}
  </div>;
}
