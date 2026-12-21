import React, { useEffect, useRef, useState } from 'react';
import cameraService from '../../services/cameraService';

export default function WebRTCPlayer({ cameraId, isActive, onStateChange, onVideoDimensions }) {
  const videoRef = useRef(null);
  const [playerState, setPlayerState] = useState(isActive ? 'connecting' : 'offline');

  const updateState = (next) => {
    setPlayerState(next);
    if (onStateChange) onStateChange(next);
  };

  useEffect(() => {
    if (!cameraId || !isActive) {
      updateState('offline');
      return undefined;
    }

    let cancelled = false;
    let pc = null;
    let retryTimer = null;
    let retryDelayMs = 2000;

    const cleanupConnection = () => {
      if (retryTimer) {
        clearTimeout(retryTimer);
        retryTimer = null;
      }
      if (pc) {
        try {
          pc.ontrack = null;
          pc.onconnectionstatechange = null;
          pc.close();
        } catch {
          // ignore close errors
        }
        pc = null;
      }
      if (videoRef.current && videoRef.current.srcObject) {
        videoRef.current.srcObject = null;
      }
    };

    const scheduleReconnect = (nextState = 'reconnecting') => {
      if (cancelled) return;
      cleanupConnection();
      updateState(nextState);
      retryTimer = setTimeout(() => {
        if (!cancelled) startWhep();
      }, retryDelayMs);
      retryDelayMs = Math.min(30000, retryDelayMs * 2);
    };

    const startWhep = async () => {
      if (cancelled) return;
      updateState('connecting');
      try {
        const info = await cameraService.getStreamInfo(cameraId);
        if (cancelled) return;
        const whepUrl = info?.whep_url || info?.webrtc_url;
        const token = info?.stream_token;
        if (!info?.is_active || !whepUrl || !token) {
          scheduleReconnect('offline');
          return;
        }

        pc = new RTCPeerConnection({
          iceServers: info.ice_servers || [{ urls: 'stun:stun.l.google.com:19302' }],
        });
        pc.addTransceiver('video', { direction: 'recvonly' });

        pc.ontrack = (event) => {
          if (cancelled || !videoRef.current) return;
          if (event.streams && event.streams[0]) {
            videoRef.current.srcObject = event.streams[0];
          }
          retryDelayMs = 2000;
          updateState('live');
        };

        pc.onconnectionstatechange = () => {
          if (cancelled || !pc) return;
          const st = pc.connectionState;
          if (st === 'connected') {
            retryDelayMs = 2000;
            updateState('live');
          } else if (st === 'disconnected' || st === 'failed' || st === 'closed') {
            scheduleReconnect('reconnecting');
          }
        };

        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);

        const resp = await fetch(whepUrl, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/sdp',
            Authorization: `Bearer ${token}`,
          },
          body: offer.sdp,
        });

        if (!resp.ok) {
          scheduleReconnect(resp.status === 404 ? 'reconnecting' : 'error');
          return;
        }

        const answerSdp = await resp.text();
        if (cancelled || !pc) return;
        await pc.setRemoteDescription({ type: 'answer', sdp: answerSdp });
      } catch {
        scheduleReconnect('reconnecting');
      }
    };

    startWhep();

    return () => {
      cancelled = true;
      cleanupConnection();
    };
  }, [cameraId, isActive]);

  return (
    <video
      ref={videoRef}
      autoPlay
      playsInline
      muted
      data-stream-state={playerState}
      onLoadedMetadata={(e) => {
        const v = e.currentTarget;
        if (v.videoWidth > 0 && v.videoHeight > 0) {
          onVideoDimensions?.({ width: v.videoWidth, height: v.videoHeight });
        }
      }}
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        objectFit: 'cover',
        display: playerState === 'live' ? 'block' : 'none',
        zIndex: 1,
      }}
    />
  );
}
