import React, { useEffect, useRef, useState } from 'react';
import cameraService from '../../services/cameraService';

/**
 * Wait briefly for ICE candidates (complete, or first srflx + 120ms, max 550ms)
 * so the WHEP POST SDP already includes reachable candidates for sub-second startup.
 */
function waitForIceCandidatesFast(pc, maxWaitMs = 380) {
  if (pc.iceGatheringState === 'complete') {
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    let settled = false;
    let srflxTimer = null;
    const finish = () => {
      if (settled) return;
      settled = true;
      clearTimeout(hardTimer);
      if (srflxTimer) clearTimeout(srflxTimer);
      pc.removeEventListener('icegatheringstatechange', onState);
      pc.removeEventListener('icecandidate', onCand);
      resolve();
    };
    const onState = () => {
      if (pc.iceGatheringState === 'complete') finish();
    };
    const onCand = (ev) => {
      if (!ev.candidate) {
        finish();
        return;
      }
      const c = ev.candidate.candidate || '';
      if ((c.includes(' typ srflx ') || c.includes(' typ relay ')) && !srflxTimer) {
        srflxTimer = setTimeout(finish, 80);
      }
    };
    const hardTimer = setTimeout(finish, maxWaitMs);
    pc.addEventListener('icegatheringstatechange', onState);
    pc.addEventListener('icecandidate', onCand);
  });
}

export default function WebRTCPlayer({
  cameraId,
  isActive,
  onStateChange,
  onVideoDimensions,
  objectFit = 'cover',
}) {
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
    let disconnectGraceTimer = null;
    let retryDelayMs = 1000;

    const cleanupConnection = () => {
      if (retryTimer) {
        clearTimeout(retryTimer);
        retryTimer = null;
      }
      if (disconnectGraceTimer) {
        clearTimeout(disconnectGraceTimer);
        disconnectGraceTimer = null;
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
      retryDelayMs = Math.min(3000, Math.round(retryDelayMs * 1.5));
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
          iceCandidatePoolSize: 2,
          bundlePolicy: 'max-bundle',
        });
        pc.addTransceiver('video', { direction: 'recvonly' });

        pc.ontrack = (event) => {
          if (cancelled || !videoRef.current) return;
          // 150ms playout/jitter target (~1.3x WAN RTT): keeps real-time responsiveness while
          // giving WebRTC NACK time to recover dropped UDP packets cleanly with zero green artifacts.
          try {
            if (event.receiver) {
              if ('playoutDelayHint' in event.receiver) {
                event.receiver.playoutDelayHint = 0.15;
              }
              if ('jitterBufferTarget' in event.receiver) {
                event.receiver.jitterBufferTarget = 150;
              }
            }
          } catch {
            // Browser does not support playoutDelayHint/jitterBufferTarget
          }
          if (event.streams && event.streams[0]) {
            videoRef.current.srcObject = event.streams[0];
          } else if (event.track) {
            videoRef.current.srcObject = new MediaStream([event.track]);
          }
          videoRef.current.play?.().catch(() => {});
          retryDelayMs = 1000;
          updateState('live');
        };

        pc.onconnectionstatechange = () => {
          if (cancelled || !pc) return;
          const st = pc.connectionState;
          if (st === 'connected') {
            if (disconnectGraceTimer) {
              clearTimeout(disconnectGraceTimer);
              disconnectGraceTimer = null;
            }
            retryDelayMs = 1000;
            updateState('live');
          } else if (st === 'disconnected') {
            // Allow transient Wi-Fi jitter to self-heal for 2.5s before tearing down stream
            if (!disconnectGraceTimer) {
              disconnectGraceTimer = setTimeout(() => {
                disconnectGraceTimer = null;
                if (!cancelled && pc && pc.connectionState === 'disconnected') {
                  scheduleReconnect('reconnecting');
                }
              }, 2500);
            }
          } else if (st === 'failed' || st === 'closed') {
            scheduleReconnect('reconnecting');
          }
        };

        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        await waitForIceCandidatesFast(pc, 380);
        if (cancelled || !pc) return;

        const localSdp = pc.localDescription?.sdp || offer.sdp;
        const resp = await fetch(whepUrl, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/sdp',
            Authorization: `Bearer ${token}`,
          },
          body: localSdp,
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
        objectFit,
        display: playerState === 'live' ? 'block' : 'none',
        zIndex: 1,
      }}
    />
  );
}
