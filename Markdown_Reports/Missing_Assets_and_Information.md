# Operix Graduation Presentation — Missing Assets & Pending Information

This document records items that are intentionally marked as **Partial / Adapter-Ready** or **Planned Future Roadmap** in the presentation so no unimplemented capability is overstated during the defense.

---

## 1. Models & Weights Not Yet Bundled in Production

| Module | Current State in Repository | What Is Needed for Full Production Activation |
|---|---|---|
| **Person Tracking (`yolo26n.pt` + ByteTrack)** | `PersonTrackingProvider` and restricted-zone debouncer are implemented in code and tested in isolation. | Provide/bundle `yolo26n.pt` weights and register the provider in `EdgeAgent/main.py`. |
| **Fire & Smoke Detection (`FireAdapter`)** | `FireAdapter` interface is integrated into the CV `ModelRegistry`. | Train and evaluate a dedicated industrial fire/smoke YOLO model and place weights in the registry. |
| **Thermal Camera CV Analytics** | Database tables (`sensors`, partitioned `sensor_readings`) and frontend thermal monitoring views exist. | Connect a physical thermal camera/sensor stream and attach thermal anomaly weights. |
| **Worker Fatigue Detection** | Architectural scope defined (eye closure, yawning, head pose). | Train/integrate a facial landmark or fatigue classification model into the edge inference pipeline. |
| **Cross-Camera Worker Re-ID** | Planned architecture under Tier 1. | Add appearance-embedding extractor + cross-camera track matching service. |

## 2. Optional Live Demo Media Enhancements

- **Live Fall Detection Camera Capture:** Slide 11 currently showcases verified GMDCSA-24 subject-wise evaluation metrics (`160` videos, `23.8 ms` GPU latency) alongside a stylized pose-skeleton visual. If the team captures a live dashboard screenshot of a simulated fall on the physical IP camera before the defense, it can be dropped directly onto Slide 11.
- **Student Academic IDs:** Not included on the cover slide since they were not requested for the presentation; can be added in PowerPoint if required by the committee.
