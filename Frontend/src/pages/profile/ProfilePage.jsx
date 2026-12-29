import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useAuth } from '../../context/AuthContext';
import { useData } from '../../context/DataContext';
import { useLanguage } from '../../context/LanguageContext';
import { authService, userService } from '../../services';
import {
  ArrowLeft,
  Briefcase,
  Building2,
  Camera,
  Check,
  CheckCircle2,
  Eye,
  EyeOff,
  Globe,
  KeyRound,
  Loader2,
  Lock,
  LogOut,
  Mail,
  MapPin,
  Phone,
  PhoneCall,
  RotateCcw,
  Save,
  Shield,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  User
} from 'lucide-react';

/**
 * Center-crops and compresses any chosen photo into a sharp 256x256 square
 * raster Data URI (~15–35 KB) so it saves reliably to PostgreSQL and renders
 * instantaneously across Desktop & Mobile.
 */
function compressAvatarFile(file, size = 256) {
  return new Promise((resolve, reject) => {
    const allowed = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'];
    if (!allowed.includes((file.type || '').toLowerCase())) {
      reject(new Error('Please select a JPG, PNG, or WebP image file.'));
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      reject(new Error('Image is too large (max 10 MB before compression).'));
      return;
    }

    const reader = new FileReader();
    reader.onerror = () => reject(new Error('Failed to read the selected image.'));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error('Invalid or corrupted image file.'));
      img.onload = () => {
        try {
          const canvas = document.createElement('canvas');
          canvas.width = size;
          canvas.height = size;
          const ctx = canvas.getContext('2d');
          if (!ctx) {
            reject(new Error('Canvas is unavailable in this browser.'));
            return;
          }
          const minSide = Math.min(img.width, img.height);
          const sx = Math.floor((img.width - minSide) / 2);
          const sy = Math.floor((img.height - minSide) / 2);
          ctx.imageSmoothingEnabled = true;
          ctx.imageSmoothingQuality = 'high';
          ctx.drawImage(img, sx, sy, minSide, minSide, 0, 0, size, size);

          let dataUrl = canvas.toDataURL('image/webp', 0.86);
          if (!dataUrl.startsWith('data:image/webp')) {
            dataUrl = canvas.toDataURL('image/jpeg', 0.86);
          }
          resolve(dataUrl);
        } catch (err) {
          reject(err);
        }
      };
      img.src = String(reader.result || '');
    };
    reader.readAsDataURL(file);
  });
}

export default function ProfilePage() {
  const { currentUser, role, logout, updateUserProfile, isViewer } = useAuth();
  const { factory } = useData();
  const { t, tStatus, tRole, isArabic } = useLanguage();
  const navigate = useNavigate();
  const fileInputRef = useRef(null);

  const user = currentUser || {
    name: 'Operix User',
    email: '',
    phone: '',
    contact_number: '',
    address: '',
    job_title: '',
    bio: '',
    avatar_url: null,
    initials: 'OP',
    role: role || 'Viewer',
    factory: factory?.name || 'Operix Plant',
    timezone: factory?.timezone || 'UTC',
    status: 'Active',
    memberships: []
  };

  const memberships =
    user.memberships && Array.isArray(user.memberships) && user.memberships.length > 0
      ? user.memberships
      : [{ factory: user.factory || factory?.name || 'Factory Workspace', role: user.role || role, status: 'Active' }];

  const [activeTab, setActiveTab] = useState('personal');

  // Personal & Contact Form State (always clean & directly editable — no cramped side drawer)
  const [formState, setFormState] = useState({
    full_name: user.name || user.full_name || '',
    job_title: user.job_title || '',
    email: user.email || '',
    phone: user.phone || '',
    contact_number: user.contact_number || '',
    address: user.address || '',
    bio: user.bio || ''
  });
  const [avatarPreview, setAvatarPreview] = useState(user.avatar_url || null);
  const [avatarSaving, setAvatarSaving] = useState(false);
  const [profileSaving, setProfileSaving] = useState(false);
  const [feedback, setFeedback] = useState(null); // { type: 'success' | 'error', text: string }

  // Role Permissions
  const [rolePerms, setRolePerms] = useState([]);

  // Password Change State
  const [pwdForm, setPwdForm] = useState({
    currentPassword: '',
    newPassword: '',
    confirmPassword: ''
  });
  const [showPwd, setShowPwd] = useState({ current: false, next: false, confirm: false });
  const [pwdSaving, setPwdSaving] = useState(false);
  const [pwdFeedback, setPwdFeedback] = useState(null);

  // Sync form when hydrated from /api/v1/auth/me
  useEffect(() => {
    setFormState({
      full_name: user.name || user.full_name || '',
      job_title: user.job_title || '',
      email: user.email || '',
      phone: user.phone || '',
      contact_number: user.contact_number || '',
      address: user.address || '',
      bio: user.bio || ''
    });
    setAvatarPreview(user.avatar_url || null);
  }, [
    user.name,
    user.full_name,
    user.job_title,
    user.email,
    user.phone,
    user.contact_number,
    user.address,
    user.bio,
    user.avatar_url
  ]);

  useEffect(() => {
    if (isViewer) {
      setRolePerms([]);
      return;
    }
    userService
      .getRoles()
      .then((roles) => {
        if (!Array.isArray(roles)) return;
        const matched = roles.find(
          (r) =>
            String(r.code || '').toLowerCase() === String(user.role_code || '').toLowerCase() ||
            String(r.name || '').toLowerCase() === String(user.role || '').toLowerCase()
        );
        if (matched?.permissions) {
          setRolePerms(matched.permissions);
        }
      })
      .catch(() => {});
  }, [user.role_code, user.role, isViewer]);

  const isFormDirty = useMemo(() => {
    return (
      formState.full_name.trim() !== String(user.name || user.full_name || '').trim() ||
      formState.job_title.trim() !== String(user.job_title || '').trim() ||
      formState.email.trim().toLowerCase() !== String(user.email || '').trim().toLowerCase() ||
      formState.phone.trim() !== String(user.phone || '').trim() ||
      formState.contact_number.trim() !== String(user.contact_number || '').trim() ||
      formState.address.trim() !== String(user.address || '').trim() ||
      formState.bio.trim() !== String(user.bio || '').trim()
    );
  }, [formState, user]);

  const handleFieldChange = (field) => (e) => {
    setFormState((prev) => ({ ...prev, [field]: e.target.value }));
    if (feedback) setFeedback(null);
  };

  const handleResetForm = () => {
    setFormState({
      full_name: user.name || user.full_name || '',
      job_title: user.job_title || '',
      email: user.email || '',
      phone: user.phone || '',
      contact_number: user.contact_number || '',
      address: user.address || '',
      bio: user.bio || ''
    });
    setFeedback(null);
  };

  const handleAvatarSelected = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;

    setFeedback(null);
    setAvatarSaving(true);
    const previousAvatar = avatarPreview;

    try {
      const compressedDataUrl = await compressAvatarFile(file, 256);
      setAvatarPreview(compressedDataUrl);
      const updated = await authService.updateProfile({ avatar_url: compressedDataUrl });
      updateUserProfile({ avatar_url: updated?.avatar_url ?? compressedDataUrl });
      setFeedback({
        type: 'success',
        text: isArabic
          ? 'تم تحديث صورتك الشخصية وحفظها في قاعدة البيانات بنجاح.'
          : 'Profile photo updated and saved to your account.'
      });
    } catch (err) {
      setAvatarPreview(previousAvatar);
      setFeedback({
        type: 'error',
        text:
          err?.message ||
          (isArabic ? 'تعذر رفع الصورة، يرجى تجربة صورة JPG أو PNG.' : 'Unable to save profile photo.')
      });
    } finally {
      setAvatarSaving(false);
    }
  };

  const handleRemoveAvatar = async () => {
    if (!avatarPreview) return;
    setFeedback(null);
    setAvatarSaving(true);
    const previousAvatar = avatarPreview;

    try {
      setAvatarPreview(null);
      await authService.updateProfile({ remove_avatar: true });
      updateUserProfile({ avatar_url: null });
      setFeedback({
        type: 'success',
        text: isArabic ? 'تمت إزالة الصورة الشخصية.' : 'Profile photo removed.'
      });
    } catch (err) {
      setAvatarPreview(previousAvatar);
      setFeedback({
        type: 'error',
        text: err?.message || (isArabic ? 'تعذر إزالة الصورة.' : 'Failed to remove profile photo.')
      });
    } finally {
      setAvatarSaving(false);
    }
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setFeedback(null);

    const cleanName = formState.full_name.trim();
    const cleanEmail = formState.email.trim().toLowerCase();

    if (cleanName.length < 2) {
      setFeedback({
        type: 'error',
        text: isArabic ? 'يجب أن يكون الاسم الكامل حرفين على الأقل.' : 'Full name must be at least 2 characters.'
      });
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setFeedback({
        type: 'error',
        text: isArabic ? 'يرجى إدخال بريد إلكتروني صحيح.' : 'Please enter a valid email address.'
      });
      return;
    }

    setProfileSaving(true);
    try {
      const payload = {
        full_name: cleanName,
        email: cleanEmail,
        phone: formState.phone.trim(),
        contact_number: formState.contact_number.trim(),
        address: formState.address.trim(),
        job_title: formState.job_title.trim(),
        bio: formState.bio.trim()
      };
      const updated = await authService.updateProfile(payload);
      updateUserProfile({
        name: updated?.full_name || cleanName,
        full_name: updated?.full_name || cleanName,
        email: updated?.email || cleanEmail,
        phone: updated?.phone ?? payload.phone,
        contact_number: updated?.contact_number ?? payload.contact_number,
        address: updated?.address ?? payload.address,
        job_title: updated?.job_title ?? payload.job_title,
        bio: updated?.bio ?? payload.bio,
        ...(updated?.avatar_url !== undefined ? { avatar_url: updated.avatar_url } : {})
      });
      setFeedback({
        type: 'success',
        text: isArabic
          ? 'تم حفظ بيانات ملفك الشخصي في قاعدة البيانات بنجاح.'
          : 'Your profile details have been saved to the database.'
      });
    } catch (err) {
      setFeedback({
        type: 'error',
        text:
          err?.message ||
          (isArabic ? 'حدث خطأ أثناء حفظ البيانات. حاول مرة أخرى.' : 'Failed to save profile details.')
      });
    } finally {
      setProfileSaving(false);
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setPwdFeedback(null);

    if (!pwdForm.currentPassword) {
      setPwdFeedback({
        type: 'error',
        text: isArabic ? 'يرجى إدخال كلمة المرور الحالية.' : 'Please enter your current password.'
      });
      return;
    }
    if (pwdForm.newPassword.length < 6) {
      setPwdFeedback({
        type: 'error',
        text: isArabic
          ? 'يجب أن تتكون كلمة المرور الجديدة من 6 أحرف على الأقل.'
          : 'New password must be at least 6 characters.'
      });
      return;
    }
    if (pwdForm.newPassword !== pwdForm.confirmPassword) {
      setPwdFeedback({
        type: 'error',
        text: isArabic ? 'كلمتا المرور غير متطابقتين.' : 'New password and confirmation do not match.'
      });
      return;
    }

    setPwdSaving(true);
    try {
      await authService.changePassword({
        currentPassword: pwdForm.currentPassword,
        newPassword: pwdForm.newPassword
      });
      setPwdForm({ currentPassword: '', newPassword: '', confirmPassword: '' });
      setPwdFeedback({
        type: 'success',
        text: isArabic ? 'تم تغيير كلمة المرور بنجاح.' : 'Your password has been updated successfully.'
      });
    } catch (err) {
      setPwdFeedback({
        type: 'error',
        text: err?.message || (isArabic ? 'تعذر تغيير كلمة المرور.' : 'Failed to update password.')
      });
    } finally {
      setPwdSaving(false);
    }
  };

  const handleSignOut = () => {
    logout();
    navigate('/login');
  };

  const tabs = [
    {
      id: 'personal',
      label: isArabic ? 'البيانات الشخصية والتواصل' : 'Personal & Contact Info',
      icon: User
    },
    {
      id: 'workspace',
      label: isArabic ? 'مساحة العمل والصلاحيات' : 'Workspace & Permissions',
      icon: ShieldCheck
    },
    {
      id: 'security',
      label: isArabic ? 'الأمان وكلمة المرور' : 'Security & Password',
      icon: Lock
    }
  ];

  return (
    <>
      <Navbar
        title={t('profile.title')}
        subtitle={
          isArabic
            ? 'إدارة صورتك الشخصية، بيانات التواصل، وصلاحيات حسابك في Operix'
            : 'Manage your profile photo, contact details, workspace role, and security'
        }
        rightActions={
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate('/')}>
            <ArrowLeft size={14} className="rtl-flip-icon" />
            <span>{t('common.backToDashboard')}</span>
          </button>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="profile"
          compact
          title={formState.full_name || user.name || t('profile.title')}
          description={
            isArabic
              ? 'صورتك الشخصية، معلومات التواصل، ومساحة العمل في مكان واحد منظم.'
              : t('profile.bannerDesc')
          }
        />

        <div className="profile-studio">
          {/* Hidden file input for instant photo uploads */}
          <input
            ref={fileInputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={handleAvatarSelected}
            style={{ display: 'none' }}
          />

          {/* Full-Width Modern Hero Identity Header */}
          <section className="profile-hero-card">
            <div className="profile-hero-cover">
              <div className="profile-hero-cover-grid" />
              <div className="profile-hero-cover-badge">
                <Sparkles size={13} />
                <span>{isArabic ? 'الملف الشخصي · Operix' : 'Operix Member Identity'}</span>
              </div>
            </div>

            <div className="profile-hero-body">
              <div className="profile-hero-identity">
                {/* Interactive Avatar Stage */}
                <div className="profile-avatar-stage">
                  <div className="profile-avatar-ring">
                    <div className="profile-avatar-circle">
                      {avatarPreview ? (
                        <img
                          src={avatarPreview}
                          alt={formState.full_name || user.name}
                          className="profile-avatar-photo"
                        />
                      ) : (
                        <span>{user.initials || 'OP'}</span>
                      )}
                      {avatarSaving && (
                        <div className="profile-avatar-loading">
                          <Loader2 size={24} className="spin-anim" />
                        </div>
                      )}
                    </div>
                    <button
                      type="button"
                      className="profile-avatar-camera-btn"
                      onClick={() => fileInputRef.current?.click()}
                      disabled={avatarSaving}
                      title={isArabic ? 'تغيير الصورة الشخصية' : 'Upload or change photo'}
                      aria-label={isArabic ? 'تغيير الصورة الشخصية' : 'Upload or change photo'}
                    >
                      <Camera size={16} />
                    </button>
                  </div>
                </div>

                {/* User Name, Role Pills & Quick Photo Controls */}
                <div className="profile-hero-info">
                  <div className="profile-hero-name-row">
                    <h2 className="profile-hero-name">
                      {formState.full_name || user.name || 'Operix User'}
                    </h2>
                    <span className="status-pill online" style={{ fontSize: '11.5px' }}>
                      <span className="badge-dot" />
                      {tStatus(user.status || 'Active')}
                    </span>
                  </div>

                  {formState.job_title && (
                    <div className="profile-hero-jobtitle">{formState.job_title}</div>
                  )}

                  <div className="profile-hero-badges">
                    <span className="profile-meta-badge role">
                      <Shield size={13} />
                      <span>{tRole(user.role || role)}</span>
                    </span>
                    <span className="profile-meta-badge">
                      <Building2 size={13} />
                      <span>{user.factory || factory?.name || t('common.operixPlant')}</span>
                    </span>
                    <span className="profile-meta-badge">
                      <Globe size={13} />
                      <span>{factory?.timezone || user.timezone || 'UTC'}</span>
                    </span>
                  </div>
                </div>
              </div>

              {/* Direct Photo Upload / Remove Action Controls */}
              <div className="profile-hero-actions">
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  disabled={avatarSaving}
                  onClick={() => fileInputRef.current?.click()}
                >
                  {avatarSaving ? <Loader2 size={14} className="spin-anim" /> : <Upload size={14} />}
                  <span>
                    {avatarPreview
                      ? (isArabic ? 'تغيير الصورة' : 'Change Photo')
                      : (isArabic ? 'رفع صورة شخصية' : 'Upload Photo')}
                  </span>
                </button>
                {avatarPreview && (
                  <button
                    type="button"
                    className="btn btn-outline btn-sm profile-remove-photo-btn"
                    disabled={avatarSaving}
                    onClick={handleRemoveAvatar}
                  >
                    <Trash2 size={14} />
                    <span>{isArabic ? 'حذف' : 'Remove'}</span>
                  </button>
                )}
              </div>
            </div>

            {/* Live Contact Summary Strip */}
            <div className="profile-contact-strip">
              <div className="profile-contact-chip">
                <Mail size={14} />
                <span dir="ltr">{formState.email || user.email || '—'}</span>
              </div>
              <div className="profile-contact-chip">
                <Phone size={14} />
                <span dir="ltr">
                  {formState.phone || (isArabic ? 'أضف رقم هاتفك' : 'Add phone number')}
                </span>
              </div>
              <div className="profile-contact-chip">
                <PhoneCall size={14} />
                <span dir="ltr">
                  {formState.contact_number || (isArabic ? 'أضف رقم تواصل إضافي' : 'Add contact number')}
                </span>
              </div>
              <div className="profile-contact-chip">
                <MapPin size={14} />
                <span>
                  {formState.address || (isArabic ? 'أضف عنوانك' : 'Add address')}
                </span>
              </div>
            </div>
          </section>

          {/* Clean Full-Width Segmented Tab Switcher */}
          <nav className="profile-tabs-bar" aria-label="Profile sections">
            {tabs.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  className={`profile-tab-btn ${isActive ? 'active' : ''}`}
                  onClick={() => setActiveTab(tab.id)}
                >
                  <Icon size={16} />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </nav>

          {/* TAB 1: Full-Width Personal & Contact Details Editor */}
          {activeTab === 'personal' && (
            <form className="profile-panel-card" onSubmit={handleSaveProfile}>
              <div className="profile-panel-header">
                <div>
                  <h3 className="profile-panel-title">
                    {isArabic ? 'البيانات الشخصية ومعلومات التواصل' : 'Personal & Contact Details'}
                  </h3>
                  <p className="profile-panel-subtitle">
                    {isArabic
                      ? 'عدّل اسمك، بريدك الإلكتروني، أرقام التواصل، وعنوانك مباشرة وسيتم حفظها فورًا في قاعدة البيانات.'
                      : 'Edit your name, email, phone numbers, and address directly — changes persist immediately to your Operix account.'}
                  </p>
                </div>
                {isFormDirty && (
                  <span className="status-pill warning" style={{ fontSize: '11.5px' }}>
                    <span className="badge-dot" />
                    {isArabic ? 'تعديلات غير محفوظة' : 'Unsaved changes'}
                  </span>
                )}
              </div>

              {feedback && (
                <div
                  className={`profile-feedback-banner ${feedback.type}`}
                  role="status"
                >
                  {feedback.type === 'success' ? <CheckCircle2 size={16} /> : <Shield size={16} />}
                  <span>{feedback.text}</span>
                </div>
              )}

              {/* Section A: Identity */}
              <div className="profile-form-section">
                <div className="profile-section-eyebrow">
                  {isArabic ? 'الهوية المهنية' : 'Identity'}
                </div>
                <div className="profile-form-grid">
                  <div className="profile-field-group">
                    <label className="form-label" htmlFor="prof-fullname">
                      {isArabic ? 'الاسم الكامل' : 'Full Name'}
                    </label>
                    <div className="profile-input-wrap">
                      <User size={16} className="profile-input-icon" />
                      <input
                        id="prof-fullname"
                        type="text"
                        className="form-control profile-input"
                        value={formState.full_name}
                        onChange={handleFieldChange('full_name')}
                        placeholder={isArabic ? 'اكتب اسمك الكامل' : 'Enter your full name'}
                        required
                      />
                    </div>
                  </div>

                  <div className="profile-field-group">
                    <label className="form-label" htmlFor="prof-jobtitle">
                      {isArabic ? 'المسمى الوظيفي' : 'Job Title'}
                    </label>
                    <div className="profile-input-wrap">
                      <Briefcase size={16} className="profile-input-icon" />
                      <input
                        id="prof-jobtitle"
                        type="text"
                        className="form-control profile-input"
                        value={formState.job_title}
                        onChange={handleFieldChange('job_title')}
                        placeholder={
                          isArabic ? 'مثال: مهندس السلامة الصناعية' : 'e.g. Industrial Safety Engineer'
                        }
                      />
                    </div>
                  </div>

                  <div className="profile-field-group profile-field-full">
                    <label className="form-label" htmlFor="prof-email">
                      {isArabic ? 'البريد الإلكتروني' : 'Email Address'}
                    </label>
                    <div className="profile-input-wrap">
                      <Mail size={16} className="profile-input-icon" />
                      <input
                        id="prof-email"
                        type="email"
                        dir="ltr"
                        className="form-control profile-input"
                        value={formState.email}
                        onChange={handleFieldChange('email')}
                        placeholder="name@company.com"
                        required
                      />
                    </div>
                  </div>
                </div>
              </div>

              {/* Section B: Contact & Address */}
              <div className="profile-form-section">
                <div className="profile-section-eyebrow">
                  {isArabic ? 'معلومات التواصل والعنوان' : 'Contact & Location'}
                </div>
                <div className="profile-form-grid">
                  <div className="profile-field-group">
                    <label className="form-label" htmlFor="prof-phone">
                      {isArabic ? 'رقم الهاتف الأساسي' : 'Primary Phone Number'}
                    </label>
                    <div className="profile-input-wrap">
                      <Phone size={16} className="profile-input-icon" />
                      <input
                        id="prof-phone"
                        type="tel"
                        dir="ltr"
                        className="form-control profile-input"
                        value={formState.phone}
                        onChange={handleFieldChange('phone')}
                        placeholder="+20 100 000 0000"
                      />
                    </div>
                  </div>

                  <div className="profile-field-group">
                    <label className="form-label" htmlFor="prof-contact">
                      {isArabic ? 'رقم التواصل الإضافي / الطوارئ' : 'Contact / Emergency Number'}
                    </label>
                    <div className="profile-input-wrap">
                      <PhoneCall size={16} className="profile-input-icon" />
                      <input
                        id="prof-contact"
                        type="tel"
                        dir="ltr"
                        className="form-control profile-input"
                        value={formState.contact_number}
                        onChange={handleFieldChange('contact_number')}
                        placeholder="+20 111 000 0000"
                      />
                    </div>
                  </div>

                  <div className="profile-field-group profile-field-full">
                    <label className="form-label" htmlFor="prof-address">
                      {isArabic ? 'العنوان' : 'Address / Location'}
                    </label>
                    <div className="profile-input-wrap">
                      <MapPin size={16} className="profile-input-icon" />
                      <input
                        id="prof-address"
                        type="text"
                        className="form-control profile-input"
                        value={formState.address}
                        onChange={handleFieldChange('address')}
                        placeholder={
                          isArabic
                            ? 'مثال: مدينة السادات، المنطقة الصناعية الرابعة، المنوفية'
                            : 'e.g. Industrial Zone 4, Sadat City, Menoufia'
                        }
                      />
                    </div>
                  </div>

                  <div className="profile-field-group profile-field-full">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <label className="form-label" htmlFor="prof-bio" style={{ marginBottom: 0 }}>
                        {isArabic ? 'نبذة مختصرة / ملاحظات' : 'Short Bio / Responsibilities'}
                      </label>
                      <span className="profile-char-count">{formState.bio.length}/500</span>
                    </div>
                    <textarea
                      id="prof-bio"
                      rows={3}
                      maxLength={500}
                      className="form-control profile-textarea"
                      value={formState.bio}
                      onChange={handleFieldChange('bio')}
                      placeholder={
                        isArabic
                          ? 'أضف نبذة سريعة عن مهامك أو القسم الذي تشرف عليه...'
                          : 'Add a brief note about your operational responsibilities or department...'
                      }
                    />
                  </div>
                </div>
              </div>

              {/* Clean Full-Width Save Bar */}
              <div className="profile-save-bar">
                <div className="profile-save-hint">
                  <CheckCircle2 size={15} color="var(--accent-emerald)" />
                  <span>
                    {isArabic
                      ? 'يتم حفظ جميع البيانات والصورة بشكل آمن في قاعدة البيانات.'
                      : 'All details and your avatar are stored securely in PostgreSQL.'}
                  </span>
                </div>
                <div className="profile-save-actions">
                  {isFormDirty && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={profileSaving}
                      onClick={handleResetForm}
                    >
                      <RotateCcw size={14} />
                      <span>{isArabic ? 'تراجع' : 'Reset'}</span>
                    </button>
                  )}
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={profileSaving || !isFormDirty}
                  >
                    {profileSaving ? <Loader2 size={15} className="spin-anim" /> : <Save size={15} />}
                    <span>
                      {profileSaving
                        ? t('common.saving')
                        : (isArabic ? 'حفظ التغييرات' : 'Save Changes')}
                    </span>
                  </button>
                </div>
              </div>
            </form>
          )}

          {/* TAB 2: Workspace & Permissions */}
          {activeTab === 'workspace' && (
            <div className="profile-tab-stack">
              <section className="profile-panel-card">
                <div className="profile-panel-header">
                  <div>
                    <h3 className="profile-panel-title">{t('profile.membershipsTitle')}</h3>
                    <p className="profile-panel-subtitle">
                      {isArabic
                        ? 'المصانع ومساحات العمل المرتبط بها حسابك حاليًا.'
                        : 'Factories and operational workspaces linked to your account.'}
                    </p>
                  </div>
                </div>

                <div className="profile-workspace-grid">
                  {memberships.map((m, idx) => (
                    <div key={idx} className="profile-workspace-tile">
                      <div className="profile-workspace-icon">
                        <Building2 size={20} />
                      </div>
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div className="profile-workspace-name">{m.factory}</div>
                        <div className="profile-workspace-role">{tRole(m.role)}</div>
                      </div>
                      <span className={`status-pill ${m.status === 'Active' ? 'online' : 'warning'}`}>
                        <span className="badge-dot" />
                        {tStatus(m.status)}
                      </span>
                    </div>
                  ))}
                </div>
              </section>

              <section className="profile-panel-card">
                <div className="profile-panel-header">
                  <div>
                    <h3 className="profile-panel-title">{t('profile.permissionsTitle')}</h3>
                    <p className="profile-panel-subtitle">
                      {t('settings.accessTo', {
                        factory: user.factory || factory?.name || t('common.operixPlant')
                      })}
                    </p>
                  </div>
                  <span className="profile-meta-badge role">
                    <Shield size={13} />
                    <span>{tRole(user.role || role)}</span>
                  </span>
                </div>

                {rolePerms.length > 0 ? (
                  <div className="profile-perms-grid">
                    {rolePerms.map((perm) => (
                      <div
                        key={perm.id || perm.code}
                        className="profile-perm-chip"
                        title={perm.description}
                      >
                        <Check size={14} color="var(--accent-emerald)" />
                        <span className="font-mono">{perm.code}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
                    {isArabic
                      ? 'تُفرض الصلاحيات من الخادم وفقًا لدورك المعتمد.'
                      : `Permissions are enforced server-side according to your ${user.role || role} membership.`}
                  </div>
                )}
              </section>
            </div>
          )}

          {/* TAB 3: Security & Password */}
          {activeTab === 'security' && (
            <div className="profile-tab-stack">
              <form className="profile-panel-card" onSubmit={handleChangePassword}>
                <div className="profile-panel-header">
                  <div>
                    <h3 className="profile-panel-title">
                      {isArabic ? 'تغيير كلمة المرور' : 'Change Password'}
                    </h3>
                    <p className="profile-panel-subtitle">
                      {isArabic
                        ? 'حدّث كلمة مرور حسابك بشكل دوري للحفاظ على أمان المنصة.'
                        : 'Update your password directly to keep your industrial workspace secure.'}
                    </p>
                  </div>
                </div>

                {pwdFeedback && (
                  <div className={`profile-feedback-banner ${pwdFeedback.type}`} role="status">
                    {pwdFeedback.type === 'success' ? <CheckCircle2 size={16} /> : <Shield size={16} />}
                    <span>{pwdFeedback.text}</span>
                  </div>
                )}

                <div className="profile-form-grid">
                  <div className="profile-field-group profile-field-full">
                    <label className="form-label" htmlFor="pwd-current">
                      {isArabic ? 'كلمة المرور الحالية' : 'Current Password'}
                    </label>
                    <div className="profile-input-wrap">
                      <Lock size={16} className="profile-input-icon" />
                      <input
                        id="pwd-current"
                        type={showPwd.current ? 'text' : 'password'}
                        className="form-control profile-input profile-input-has-end"
                        value={pwdForm.currentPassword}
                        onChange={(e) => setPwdForm((p) => ({ ...p, currentPassword: e.target.value }))}
                        placeholder="••••••••"
                        required
                      />
                      <button
                        type="button"
                        className="profile-input-end-btn"
                        onClick={() => setShowPwd((s) => ({ ...s, current: !s.current }))}
                        aria-label="Toggle current password visibility"
                      >
                        {showPwd.current ? <EyeOff size={15} /> : <Eye size={15} />}
                      </button>
                    </div>
                  </div>

                  <div className="profile-field-group">
                    <label className="form-label" htmlFor="pwd-new">
                      {isArabic ? 'كلمة المرور الجديدة' : 'New Password'}
                    </label>
                    <div className="profile-input-wrap">
                      <KeyRound size={16} className="profile-input-icon" />
                      <input
                        id="pwd-new"
                        type={showPwd.next ? 'text' : 'password'}
                        className="form-control profile-input profile-input-has-end"
                        value={pwdForm.newPassword}
                        onChange={(e) => setPwdForm((p) => ({ ...p, newPassword: e.target.value }))}
                        placeholder={isArabic ? '6 أحرف على الأقل' : 'At least 6 characters'}
                        minLength={6}
                        required
                      />
                      <button
                        type="button"
                        className="profile-input-end-btn"
                        onClick={() => setShowPwd((s) => ({ ...s, next: !s.next }))}
                        aria-label="Toggle new password visibility"
                      >
                        {showPwd.next ? <EyeOff size={15} /> : <Eye size={15} />}
                      </button>
                    </div>
                  </div>

                  <div className="profile-field-group">
                    <label className="form-label" htmlFor="pwd-confirm">
                      {isArabic ? 'تأكيد كلمة المرور الجديدة' : 'Confirm New Password'}
                    </label>
                    <div className="profile-input-wrap">
                      <KeyRound size={16} className="profile-input-icon" />
                      <input
                        id="pwd-confirm"
                        type={showPwd.confirm ? 'text' : 'password'}
                        className="form-control profile-input profile-input-has-end"
                        value={pwdForm.confirmPassword}
                        onChange={(e) => setPwdForm((p) => ({ ...p, confirmPassword: e.target.value }))}
                        placeholder={isArabic ? 'أعد كتابة كلمة المرور' : 'Re-enter new password'}
                        minLength={6}
                        required
                      />
                      <button
                        type="button"
                        className="profile-input-end-btn"
                        onClick={() => setShowPwd((s) => ({ ...s, confirm: !s.confirm }))}
                        aria-label="Toggle confirm password visibility"
                      >
                        {showPwd.confirm ? <EyeOff size={15} /> : <Eye size={15} />}
                      </button>
                    </div>
                  </div>
                </div>

                <div className="profile-save-bar">
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    onClick={() => navigate('/forgot-password')}
                  >
                    <KeyRound size={14} />
                    <span>{isArabic ? 'نسيت كلمة المرور؟' : 'Forgot password?'}</span>
                  </button>
                  <button type="submit" className="btn btn-primary" disabled={pwdSaving}>
                    {pwdSaving ? <Loader2 size={15} className="spin-anim" /> : <ShieldCheck size={15} />}
                    <span>
                      {pwdSaving
                        ? t('common.saving')
                        : (isArabic ? 'تحديث كلمة المرور' : 'Update Password')}
                    </span>
                  </button>
                </div>
              </form>

              <section className="profile-panel-card profile-signout-card">
                <div>
                  <h4 style={{ fontSize: '15px', fontWeight: 800, color: 'var(--text-primary)' }}>
                    {isArabic ? 'تسجيل الخروج من الجلسة' : 'Sign Out of Session'}
                  </h4>
                  <p style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginTop: '3px' }}>
                    {isArabic
                      ? 'إنهاء جلستك الحالية على هذا المتصفح وإلغاء رمز التحديث.'
                      : 'End your active session on this browser and revoke your refresh token.'}
                  </p>
                </div>
                <button type="button" className="btn btn-outline profile-signout-btn" onClick={handleSignOut}>
                  <LogOut size={15} />
                  <span>{t('common.signOut')}</span>
                </button>
              </section>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
