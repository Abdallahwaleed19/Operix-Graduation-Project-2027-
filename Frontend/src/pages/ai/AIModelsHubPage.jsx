import React, { useEffect, useState } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator } from '../../components/common/IndustrialUI';
import { useLanguage } from '../../context/LanguageContext';
import { useFeedback } from '../../context/FeedbackContext';
import { aiModelService } from '../../services';
import {
  Cpu,
  Upload,
  Sparkles,
  ShieldCheck,
  AlertCircle,
  CheckCircle2,
  Trash2,
  Plus,
  RefreshCw,
  HardDrive,
  FileCheck2
} from 'lucide-react';

const DEFAULT_CLASS_ROWS = [
  { name: 'no_gloves', is_violation: true, severity: 'high', color: 'red', event_type: 'ppe_violation' },
  { name: 'gloves_worn', is_violation: false, severity: 'low', color: 'green', event_type: 'ppe_violation' }
];

export default function AIModelsHubPage() {
  const { isArabic } = useLanguage();
  const { showToast } = useFeedback();

  const [models, setModels] = useState([]);
  const [storageProvider, setStorageProvider] = useState('local');
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState('upload'); // 'upload' | 'open_vocab'
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  // Upload / Register form
  const [name, setName] = useState('');
  const [version, setVersion] = useState('1.0.0');
  const [taskType, setTaskType] = useState('generic_custom');
  const [modelFormat, setModelFormat] = useState('pt');
  const [weightsUrl, setWeightsUrl] = useState('');
  const [weightsFile, setWeightsFile] = useState(null);
  const [conf, setConf] = useState(0.45);
  const [iou, setIou] = useState(0.5);
  const [imgsz, setImgsz] = useState(640);
  const [targetFps, setTargetFps] = useState(3.0);
  const [ultralyticsVer, setUltralyticsVer] = useState('8.3.0');
  const [map50, setMap50] = useState('0.89');
  const [classRows, setClassRows] = useState(DEFAULT_CLASS_ROWS);

  // Open-Vocab form
  const [ovName, setOvName] = useState('');
  const [ovPrompts, setOvPrompts] = useState('no gloves, safety goggles, forklift, hairnet');
  const [ovConf, setOvConf] = useState(0.35);

  // Handover Checklist validation preview
  const [handoverReport, setHandoverReport] = useState(null);

  const loadModels = async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await aiModelService.listModels();
      setModels(res?.items || []);
      setStorageProvider(res?.storage_provider || 'local');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load registered AI models.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadModels();
  }, []);

  const buildClassMap = () => {
    const out = {};
    for (const r of classRows) {
      const k = String(r.name || '').trim().toLowerCase().replace(/\s+/g, '_');
      if (!k) continue;
      out[k] = {
        is_violation: Boolean(r.is_violation),
        severity: r.severity || 'medium',
        color: r.is_violation ? 'red' : 'green',
        event_type: r.event_type || 'ppe_violation',
        display_label: r.name.replace(/_/g, ' ')
      };
    }
    return out;
  };

  const handleValidateHandover = async () => {
    setErrorMsg('');
    try {
      const detectedExt = weightsFile?.name?.includes('.')
        ? weightsFile.name.split('.').pop().toLowerCase()
        : modelFormat;
      const report = await aiModelService.validateHandover({
        name: name.trim() || 'Candidate Model',
        model_format: detectedExt,
        task_type: taskType,
        class_map_json: buildClassMap(),
        file_size_bytes: weightsFile ? weightsFile.size : undefined,
        imgsz: Number(imgsz),
        confidence_threshold: Number(conf),
        iou_threshold: Number(iou),
        ultralytics_version: ultralyticsVer || undefined,
        evaluation_metrics: map50 ? { map50: parseFloat(map50) } : {}
      });
      setHandoverReport(report);
    } catch (err) {
      setErrorMsg(err.message || 'Handover validation failed.');
    }
  };

  const handleRegisterOrUpload = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg('');
    try {
      const classMap = buildClassMap();
      const evalMetrics = map50 ? { map50: parseFloat(map50) } : {};
      if (weightsFile) {
        await aiModelService.uploadModelWeights(weightsFile, {
          name: name.trim(),
          version: version.trim(),
          task_type: taskType,
          confidence_threshold: Number(conf),
          iou_threshold: Number(iou),
          imgsz: Number(imgsz),
          target_fps: Number(targetFps),
          ultralytics_version: ultralyticsVer,
          class_map_json: classMap,
          evaluation_metrics: evalMetrics
        });
      } else {
        await aiModelService.registerModel({
          name: name.trim(),
          version: version.trim(),
          task_type: taskType,
          model_format: modelFormat,
          weights_url: weightsUrl.trim() || null,
          confidence_threshold: Number(conf),
          iou_threshold: Number(iou),
          imgsz: Number(imgsz),
          target_fps: Number(targetFps),
          ultralytics_version: ultralyticsVer,
          class_map_json: classMap,
          evaluation_metrics: evalMetrics
        });
      }
      showToast({
        type: 'success',
        title: isArabic ? 'تم تسجيل الموديل بنجاح' : 'AI Model Registered',
        message: isArabic
          ? 'سيقوم EdgeAgent بمزامنته وتفعيله تلقائياً (OTA Hot-Swap).'
          : 'EdgeAgent will sync, verify SHA-256, and hot-swap it automatically.'
      });
      setName('');
      setWeightsFile(null);
      setWeightsUrl('');
      setHandoverReport(null);
      await loadModels();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to register AI model.');
    } finally {
      setBusy(false);
    }
  };

  const handleCreateOpenVocab = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg('');
    try {
      const prompts = ovPrompts
        .split(',')
        .map((p) => p.trim())
        .filter(Boolean);
      if (prompts.length === 0) {
        throw new Error('Enter at least one prompt item.');
      }
      await aiModelService.registerModel({
        name: ovName.trim() || 'Open-Vocabulary Safety Detector',
        version: '1.0.0',
        task_type: 'open_vocab',
        provider_type: 'open_vocab',
        model_format: 'open_vocab',
        confidence_threshold: Number(ovConf),
        open_vocab_prompts: prompts,
        ultralytics_version: '8.3.0'
      });
      showToast({
        type: 'success',
        title: isArabic ? 'تم إنشاء موديل Open-Vocabulary' : 'Open-Vocabulary Model Ready',
        message: isArabic
          ? 'فعّله على أي كاميرا الآن من صفحة الكاميرات أو البث المباشر!'
          : 'Assign it to any camera in Edit Camera or Live Monitoring!'
      });
      setOvName('');
      await loadModels();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to create open-vocabulary model.');
    } finally {
      setBusy(false);
    }
  };

  const handleToggleActive = async (m) => {
    try {
      await aiModelService.updateModel(m.id, { is_active: !m.is_active });
      await loadModels();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to toggle model.');
    }
  };

  const handleDelete = async (m) => {
    try {
      await aiModelService.deleteModel(m.id);
      await loadModels();
    } catch (err) {
      setErrorMsg(err.message || 'Failed to delete model.');
    }
  };

  return (
    <>
      <Navbar
        title={isArabic ? 'مركز موديلات الذكاء الاصطناعي' : 'AI Models Hub'}
        subtitle={isArabic ? 'رفع الموديلات (.pt / .onnx)، Open-Vocabulary، وفحص الجاهزية (OTA)' : 'Plug-and-Play .pt/.onnx weights, Open-Vocabulary prompts & Quadro P620 handover checks'}
        rightActions={
          <button type="button" className="btn btn-secondary btn-sm" onClick={loadModels} disabled={loading}>
            <RefreshCw size={14} className={loading ? 'spin-anim' : ''} />
            <span>{isArabic ? 'تحديث' : 'Refresh'}</span>
          </button>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="assistant"
          title={isArabic ? 'مركز إدارة موديلات الرؤية الحاسوبية (Plug & Play)' : 'Plug-and-Play Computer Vision Model Registry'}
          description={
            isArabic
              ? 'ارفع أي موديل YOLO بصيغة .pt أو .onnx (أو أنشئ موديل Open-Vocabulary بالكلمات فوراً بدون تدريب) وفعّله لكل كاميرا مع فحص SHA-256 و Auto-Rollback.'
              : 'Deploy any custom .pt / .onnx YOLO model or zero-shot Open-Vocabulary detector per camera with automatic SHA-256 verification and EdgeAgent OTA hot-swap.'
          }
          badge={
            <LiveStatusIndicator
              label={isArabic ? `${models.length} موديل مسجل · تخزين ${storageProvider.toUpperCase()}` : `${models.length} Models · ${storageProvider.toUpperCase()} Storage`}
              tone={models.length > 0 ? 'online' : 'neutral'}
              pulse={models.some((m) => m.is_active)}
            />
          }
        />

        {errorMsg && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span>{errorMsg}</span>
          </div>
        )}

        <div className="grid-2col-settings">
          {/* Left: Upload Custom Model OR Zero-Shot Open-Vocab */}
          <div className="operix-card">
            <div style={{ display: 'flex', gap: '8px', marginBottom: '1.25rem', flexWrap: 'wrap' }}>
              <button
                type="button"
                className={`btn btn-sm ${activeTab === 'upload' ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setActiveTab('upload')}
              >
                <Upload size={14} />
                <span>{isArabic ? 'رفع / تسجيل موديل (.pt / .onnx)' : 'Upload / Register (.pt / .onnx)'}</span>
              </button>
              <button
                type="button"
                className={`btn btn-sm ${activeTab === 'open_vocab' ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setActiveTab('open_vocab')}
              >
                <Sparkles size={14} />
                <span>{isArabic ? 'Open-Vocabulary (بدون تدريب)' : 'Open-Vocabulary (Zero-Shot)'}</span>
              </button>
            </div>

            {activeTab === 'upload' ? (
              <form onSubmit={handleRegisterOrUpload} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label">{isArabic ? 'اسم الموديل' : 'Model Name'}</label>
                    <input
                      className="form-control"
                      placeholder="e.g. Product Quality & Fire Detector"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label">{isArabic ? 'الإصدار' : 'Version'}</label>
                    <input className="form-control font-mono" value={version} onChange={(e) => setVersion(e.target.value)} required />
                  </div>
                </div>

                <div className="form-grid-3">
                  <div className="form-group">
                    <label className="form-label">{isArabic ? 'المهمة' : 'Task Type'}</label>
                    <select className="form-control form-select" value={taskType} onChange={(e) => setTaskType(e.target.value)}>
                      <option value="generic_custom">Generic Custom (class_map)</option>
                      <option value="product_quality">Product Quality Inspection</option>
                      <option value="fire">Fire & Smoke</option>
                      <option value="ppe">PPE Compliance</option>
                      <option value="fall">Fall Detection</option>
                      <option value="detect">Object Detection</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="form-label">{isArabic ? 'الصيغة المعتمدة' : 'Approved Format'}</label>
                    <select className="form-control form-select" value={modelFormat} onChange={(e) => setModelFormat(e.target.value)}>
                      <option value="pt">.pt (Ultralytics YOLO n/s)</option>
                      <option value="onnx">.onnx (Portable ONNX)</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="form-label">Ultralytics Ver.</label>
                    <input className="form-control font-mono" value={ultralyticsVer} onChange={(e) => setUltralyticsVer(e.target.value)} />
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label">{isArabic ? 'ملف الأوزان (.pt أو .onnx — يُرفض .engine)' : 'Weights File (.pt / .onnx — .engine rejected)'}</label>
                    <input
                      type="file"
                      accept=".pt,.onnx"
                      className="form-control"
                      onChange={(e) => setWeightsFile(e.target.files?.[0] || null)}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label">{isArabic ? 'أو رابط الأوزان (R2 / S3 / HTTPS)' : 'Or Weights URL (R2 / S3 / HTTPS)'}</label>
                    <input
                      className="form-control font-mono"
                      placeholder="https://r2.operix.ai/models/fire_v1.pt"
                      value={weightsUrl}
                      onChange={(e) => setWeightsUrl(e.target.value)}
                    />
                  </div>
                </div>

                <div className="form-grid-3">
                  <div className="form-group">
                    <label className="form-label">Confidence (0–1)</label>
                    <input type="number" step="0.05" min="0.05" max="1" className="form-control font-mono" value={conf} onChange={(e) => setConf(e.target.value)} />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Image Size (imgsz)</label>
                    <input type="number" step="32" min="160" max="1280" className="form-control font-mono" value={imgsz} onChange={(e) => setImgsz(e.target.value)} />
                  </div>
                  <div className="form-group">
                    <label className="form-label">mAP@50 (Eval)</label>
                    <input type="number" step="0.01" min="0" max="1" className="form-control font-mono" value={map50} onChange={(e) => setMap50(e.target.value)} />
                  </div>
                </div>

                {/* Visual class_map_json Builder */}
                <div style={{ padding: '12px', borderRadius: '10px', backgroundColor: 'var(--bg-card-subtle)', border: '1px solid var(--border-color)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                    <strong style={{ fontSize: '12.5px' }}>
                      {isArabic ? 'خريطة الكلاسات (class_map_json: أحمر مخالفة / أخضر آمن)' : 'Class Map (Red Violation vs Green Compliant)'}
                    </strong>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setClassRows([...classRows, { name: '', is_violation: true, severity: 'high', color: 'red', event_type: 'ppe_violation' }])}
                    >
                      <Plus size={12} /> {isArabic ? 'إضافة كلاس' : 'Add Class'}
                    </button>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                    {classRows.map((row, idx) => (
                      <div key={idx} style={{ display: 'grid', gridTemplateColumns: '1.3fr 1fr 0.9fr 28px', gap: '6px', alignItems: 'center' }}>
                        <input
                          className="form-control"
                          placeholder="class_name"
                          value={row.name}
                          onChange={(e) => {
                            const next = [...classRows];
                            next[idx] = { ...row, name: e.target.value };
                            setClassRows(next);
                          }}
                        />
                        <select
                          className="form-control form-select"
                          value={row.is_violation ? 'violation' : 'safe'}
                          onChange={(e) => {
                            const isV = e.target.value === 'violation';
                            const next = [...classRows];
                            next[idx] = { ...row, is_violation: isV, color: isV ? 'red' : 'green' };
                            setClassRows(next);
                          }}
                        >
                          <option value="violation">{isArabic ? 'مخالفة (أحمر)' : 'Violation (Red)'}</option>
                          <option value="safe">{isArabic ? 'آمن (أخضر)' : 'Compliant (Green)'}</option>
                        </select>
                        <select
                          className="form-control form-select"
                          value={row.severity}
                          onChange={(e) => {
                            const next = [...classRows];
                            next[idx] = { ...row, severity: e.target.value };
                            setClassRows(next);
                          }}
                        >
                          <option value="low">Low</option>
                          <option value="medium">Medium</option>
                          <option value="high">High</option>
                          <option value="critical">Critical</option>
                        </select>
                        <button
                          type="button"
                          className="btn-icon"
                          onClick={() => setClassRows(classRows.filter((_, i) => i !== idx))}
                          aria-label="Remove class"
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Handover Validation Report Preview */}
                {handoverReport && (
                  <div style={{ padding: '12px', borderRadius: '10px', backgroundColor: handoverReport.passed ? 'var(--success-bg)' : 'var(--danger-bg)', border: '1px solid var(--border-color)', fontSize: '12.5px' }}>
                    <div style={{ fontWeight: 700, marginBottom: '6px', display: 'flex', justifyContent: 'space-between' }}>
                      <span>{isArabic ? 'تقرير فحص استلام الموديل (Handover Checklist)' : 'Handover Validation Report'}</span>
                      <span>Score: {handoverReport.score}%</span>
                    </div>
                    {handoverReport.blocking_errors?.map((e, i) => (
                      <div key={i} style={{ color: 'var(--danger-text)', marginBottom: '4px' }}>✕ {e}</div>
                    ))}
                    {handoverReport.checklist?.map((c, i) => (
                      <div key={i} style={{ display: 'flex', gap: '6px', alignItems: 'center', fontSize: '12px' }}>
                        <span>{c.passed ? '✓' : '⚠'}</span>
                        <span><strong>{c.item}:</strong> {c.detail}</span>
                      </div>
                    ))}
                  </div>
                )}

                <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
                  <button type="button" className="btn btn-outline" onClick={handleValidateHandover}>
                    <FileCheck2 size={15} />
                    <span>{isArabic ? 'فحص شروط التسليم (Quadro P620)' : 'Validate Handover Checklist'}</span>
                  </button>
                  <button type="submit" className="btn btn-primary" disabled={busy}>
                    <Cpu size={15} />
                    <span>{busy ? (isArabic ? 'جارٍ الرفع...' : 'Saving...') : (isArabic ? 'حفظ ونشر OTA' : 'Save & Publish OTA')}</span>
                  </button>
                </div>
              </form>
            ) : (
              <form onSubmit={handleCreateOpenVocab} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <p style={{ margin: 0, fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                  {isArabic
                    ? 'اكتب العناصر المطلوب رصدها بالكلام فقط (مثل: gloves, safety goggles, forklift, hairnet) وسيعمل EdgeAgent عبر YOLO-World / YOLOE فوراً بدون تدريب مسبق.'
                    : 'Specify arbitrary detection prompts in plain text (e.g. no gloves, safety goggles, forklift, hairnet) and EdgeAgent detects them immediately via YOLO-World / YOLOE with zero prior training.'}
                </p>
                <div className="form-group">
                  <label className="form-label">{isArabic ? 'اسم الموديل' : 'Detector Name'}</label>
                  <input
                    className="form-control"
                    placeholder="e.g. Line-B Zero-Shot Equipment Monitor"
                    value={ovName}
                    onChange={(e) => setOvName(e.target.value)}
                    required
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">{isArabic ? 'الكلمات المستهدفة (مفصولة بفاصلة)' : 'Target Text Prompts (comma-separated)'}</label>
                  <textarea
                    rows={3}
                    className="form-control"
                    value={ovPrompts}
                    onChange={(e) => setOvPrompts(e.target.value)}
                    required
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Confidence Threshold</label>
                  <input type="number" step="0.05" min="0.1" max="0.95" className="form-control font-mono" value={ovConf} onChange={(e) => setOvConf(e.target.value)} />
                </div>
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  <Sparkles size={15} />
                  <span>{busy ? '...' : (isArabic ? 'تفعيل Open-Vocabulary فوراً' : 'Activate Open-Vocabulary Detector')}</span>
                </button>
              </form>
            )}
          </div>

          {/* Right: Registered Models Catalog */}
          <div className="operix-card">
            <div className="card-header-flex">
              <div>
                <h3 className="card-title">{isArabic ? 'الموديلات المسجلة بالمصنع' : 'Registered Factory Models'}</h3>
                <p className="card-subtitle">
                  {isArabic ? 'متاحة للتفعيل على كل كاميرا بشكل مستقل' : 'Ready for per-camera checkbox assignment & OTA hot-swap'}
                </p>
              </div>
              <span className="status-pill neutral">
                <HardDrive size={12} /> Quadro P620 (4GB)
              </span>
            </div>

            {models.length === 0 ? (
              <div className="empty-state-box" style={{ padding: '2.5rem 1.25rem' }}>
                <Cpu size={28} color="var(--text-light)" />
                <span>{isArabic ? 'لم يتم إضافة موديلات مخصصة بعد.' : 'No custom AI models registered yet.'}</span>
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                {models.map((m) => (
                  <div
                    key={m.id}
                    style={{
                      padding: '14px',
                      borderRadius: '10px',
                      backgroundColor: 'var(--bg-card-subtle)',
                      border: '1px solid var(--border-color)'
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
                      <div>
                        <strong style={{ fontSize: '14.5px', color: 'var(--text-primary)' }}>{m.name}</strong>
                        <span className="font-mono" style={{ marginInlineStart: '8px', fontSize: '11.5px', color: 'var(--primary)' }}>
                          v{m.version} · .{m.model_format}
                        </span>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <label className="switch-wrapper">
                          <input type="checkbox" className="switch-input" checked={Boolean(m.is_active)} onChange={() => handleToggleActive(m)} />
                          <span className="switch-slider" />
                        </label>
                        <button type="button" className="btn-icon" onClick={() => handleDelete(m)} aria-label={`Delete ${m.name}`}>
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>

                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', fontSize: '11.5px', marginBottom: '8px' }}>
                      <span className="status-pill online"><CheckCircle2 size={11} /> {m.task_type}</span>
                      <span className="status-pill neutral">conf ≥ {m.confidence_threshold}</span>
                      <span className="status-pill neutral">imgsz {m.imgsz}</span>
                      {m.handover_checklist?.score != null && (
                        <span className="status-pill online">
                          <ShieldCheck size={11} /> Handover {m.handover_checklist.score}%
                        </span>
                      )}
                    </div>

                    {m.open_vocab_prompts?.length > 0 && (
                      <div style={{ fontSize: '12px', color: 'var(--text-secondary)', marginBottom: '4px' }}>
                        <strong>Prompts:</strong> {m.open_vocab_prompts.join(', ')}
                      </div>
                    )}
                    {m.sha256 && (
                      <div className="font-mono" style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                        SHA-256: {m.sha256.slice(0, 24)}…
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
