import React, { useState, useEffect } from 'react';
import {
  FileText, Upload, CheckCircle, AlertTriangle, XCircle, Search,
  Shield, LogOut, ClipboardList, Eye, RefreshCw, Send,
  FileCheck, Clock, AlertOctagon, ArrowLeft, Sparkles, Lock
} from 'lucide-react';
import { apiRequest } from './api';

const STATUS_BADGE = {
  UPLOADED: 'bg-slate-100 text-slate-700 border-slate-200',
  PROCESSING: 'bg-blue-50 text-blue-700 border-blue-200',
  NEEDS_CORRECTION: 'bg-rose-50 text-rose-700 border-rose-200',
  PENDING_REVIEW: 'bg-amber-50 text-amber-800 border-amber-200',
  READY_FOR_REVIEW: 'bg-teal-50 text-teal-700 border-teal-200',
  UNDER_REVIEW: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  APPROVED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  REJECTED: 'bg-red-50 text-red-700 border-red-200',
  ARCHIVED: 'bg-gray-100 text-gray-600 border-gray-200',
};

export default function App() {
  const [user, setUser] = useState(() => {
    const saved = localStorage.getItem('ilrdvs_user');
    return saved ? JSON.parse(saved) : null;
  });
  const [tab, setTab] = useState('records');
  const [records, setRecords] = useState([]);
  const [selectedRecord, setSelectedRecord] = useState(null);
  const [docMeta, setDocMeta] = useState(null);
  const [duplicates, setDuplicates] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [localities, setLocalities] = useState([]);
  const [stats, setStats] = useState({ total_records: 0, by_status: {} });
  const [searchQ, setSearchQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  // Login state
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loggingIn, setLoggingIn] = useState(false);

  // Upload state
  const [uploadFile, setUploadFile] = useState(null);
  const [docType, setDocType] = useState('DEED');
  const [sourceRef, setSourceRef] = useState('');
  const [uploading, setUploading] = useState(false);

  // Edit form state
  const [editForm, setEditForm] = useState({});
  const [reviewComment, setReviewComment] = useState('');

  const notify = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 4000);
  };

  const loadData = async () => {
    if (!user) return;
    try {
      const params = new URLSearchParams();
      if (searchQ) params.set('q', searchQ);
      if (statusFilter) params.set('status_filter', statusFilter);
      const [recs, locs, st] = await Promise.all([
        apiRequest(`/records?${params.toString()}`),
        apiRequest('/localities'),
        apiRequest('/stats'),
      ]);
      setRecords(recs);
      setLocalities(locs);
      setStats(st);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadData();
  }, [user, searchQ, statusFilter]);

  const handleLogin = async (e) => {
    e.preventDefault();
    setError('');
    setLoggingIn(true);
    try {
      const data = await apiRequest('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      });
      localStorage.setItem('ilrdvs_token', data.access_token);
      localStorage.setItem('ilrdvs_user', JSON.stringify(data.user));
      setUser(data.user);
      setTab('records');
    } catch (err) {
      setError(err.message);
    } finally {
      setLoggingIn(false);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('ilrdvs_token');
    localStorage.removeItem('ilrdvs_user');
    setUser(null);
    setSelectedRecord(null);
  };

  const openRecord = async (rec) => {
    setSelectedRecord(rec);
    setEditForm({
      parcel_reference: rec.parcel_reference || '',
      recorded_party_name: rec.recorded_party_name || '',
      locality_code: rec.locality_code || '',
      area_value: rec.area_value ?? '',
      area_unit: rec.area_unit || 'Acres',
      document_date: rec.document_date || '',
      change_reason: 'Operator correction',
    });
    try {
      const [doc, dups] = await Promise.all([
        apiRequest(`/documents/${rec.source_document_id}`),
        apiRequest(`/records/${rec.record_id}/duplicates`),
      ]);
      setDocMeta(doc);
      setDuplicates(dups);
      setTab('editor');
    } catch (err) {
      setError(err.message);
    }
  };

  const handleUploadAndProcess = async (e) => {
    e.preventDefault();
    if (!uploadFile) return;
    setUploading(true);
    setError('');
    try {
      const fd = new FormData();
      fd.append('file', uploadFile);
      fd.append('document_type', docType);
      if (sourceRef) fd.append('source_reference', sourceRef);

      const up = await apiRequest('/documents', { method: 'POST', body: fd });
      const processed = await apiRequest(`/documents/${up.document_id}/process`, { method: 'POST' });
      notify('Document uploaded and OCR processed successfully.');
      setUploadFile(null);
      setSourceRef('');
      await loadData();
      await openRecord(processed);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const handleSaveRecord = async (e) => {
    e.preventDefault();
    setError('');
    try {
      const payload = {
        ...editForm,
        area_value: editForm.area_value === '' ? null : parseFloat(editForm.area_value),
        document_date: editForm.document_date || null,
      };
      const updated = await apiRequest(`/records/${selectedRecord.record_id}`, {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      setSelectedRecord(updated);
      const dups = await apiRequest(`/records/${updated.record_id}/duplicates`);
      setDuplicates(dups);
      await loadData();
      notify(`Record saved & re-validated (${updated.record_status}).`);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSubmitForReview = async () => {
    try {
      const updated = await apiRequest(`/records/${selectedRecord.record_id}/submit`, { method: 'POST' });
      setSelectedRecord(updated);
      await loadData();
      notify('Submitted for reviewer verification.');
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDecision = async (decision) => {
    try {
      const updated = await apiRequest(`/records/${selectedRecord.record_id}/decision`, {
        method: 'POST',
        body: JSON.stringify({ decision, comments: reviewComment }),
      });
      setSelectedRecord(updated);
      setReviewComment('');
      await loadData();
      notify(`Record marked as ${decision}.`);
    } catch (err) {
      setError(err.message);
    }
  };

  const loadAudit = async () => {
    try {
      const logs = await apiRequest('/audit?limit=100');
      setAuditLogs(logs);
    } catch (err) {
      setError(err.message);
    }
  };

  // ==================== LOGIN SCREEN ====================
  if (!user) {
    return (
      <div className="min-h-screen flex bg-slate-950">
        {/* Left Brand Panel */}
        <div className="hidden lg:flex lg:w-1/2 bg-gradient-to-br from-indigo-900 via-slate-900 to-slate-950 p-12 flex-col justify-between text-white border-r border-slate-800">
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-indigo-500/20 border border-indigo-400/30 rounded-xl">
              <Shield className="w-7 h-7 text-indigo-400" />
            </div>
            <span className="text-xl font-bold tracking-tight">ILRDVS</span>
          </div>
          <div className="space-y-6 max-w-lg">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-500/10 border border-indigo-400/20 text-indigo-300 text-xs font-medium">
              <Sparkles className="w-3.5 h-3.5" /> Capstone E-Governance Platform
            </div>
            <h1 className="text-4xl font-bold leading-tight">
              Intelligent Land Record Digitisation & Validation
            </h1>
            <p className="text-slate-300 text-base leading-relaxed">
              Convert scanned deeds, mutation orders, and textual registers into structured, validated, and auditable digital records with human-in-the-loop review.
            </p>
            <div className="grid grid-cols-2 gap-4 pt-4">
              <div className="p-4 rounded-xl bg-white/5 border border-white/10">
                <div className="text-indigo-400 font-semibold text-sm mb-1">OCR & Extraction</div>
                <div className="text-xs text-slate-400">Automated field parsing with confidence scoring</div>
              </div>
              <div className="p-4 rounded-xl bg-white/5 border border-white/10">
                <div className="text-emerald-400 font-semibold text-sm mb-1">RBAC & Audit Trail</div>
                <div className="text-xs text-slate-400">Separation of duties & immutable event logs</div>
              </div>
            </div>
          </div>
          <div className="text-xs text-slate-500">
            Lovely Professional University • B.Tech CSE Capstone (2026–2027)
          </div>
        </div>

        {/* Right Login Form */}
        <div className="flex-1 flex items-center justify-center p-6 bg-slate-50">
          <div className="w-full max-w-md bg-white rounded-2xl shadow-xl border border-slate-200/80 p-8">
            <div className="flex items-center gap-3 mb-6 lg:hidden">
              <div className="p-2.5 bg-indigo-600 rounded-xl text-white">
                <Shield className="w-6 h-6" />
              </div>
              <div>
                <h1 className="text-xl font-bold text-slate-900">ILRDVS</h1>
                <p className="text-xs text-slate-500">Land Record Digitisation & Validation</p>
              </div>
            </div>

            <h2 className="text-2xl font-bold text-slate-900 mb-1">Welcome back</h2>
            <p className="text-sm text-slate-500 mb-6">Sign in with your authorised role credentials</p>

            {error && (
              <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-2">
                <XCircle className="w-4 h-4 shrink-0" /> {error}
              </div>
            )}

            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">Username</label>
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full px-4 py-2.5 border border-slate-300 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition text-sm"
                  placeholder="Enter username"
                  required
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full px-4 py-2.5 border border-slate-300 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition text-sm"
                  placeholder="••••••••"
                  required
                />
              </div>
              <button
                type="submit"
                disabled={loggingIn}
                className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white font-semibold rounded-xl transition shadow-sm flex items-center justify-center gap-2"
              >
                <Lock className="w-4 h-4" /> {loggingIn ? 'Signing in...' : 'Sign In'}
              </button>
            </form>

            <div className="mt-7 pt-5 border-t border-slate-200">
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">
                Quick-Fill Demo Accounts
              </p>
              <div className="grid grid-cols-2 gap-2.5 text-xs">
                {[
                  ['operator', 'operator123', 'Operator', 'Upload & Edit'],
                  ['reviewer', 'reviewer123', 'Reviewer', 'Approve / Reject'],
                  ['admin', 'admin123', 'Administrator', 'Full Access'],
                  ['viewer', 'viewer123', 'Read-Only', 'View Approved'],
                ].map(([u, p, label, desc]) => (
                  <button
                    key={u}
                    type="button"
                    onClick={() => { setUsername(u); setPassword(p); }}
                    className="p-2.5 bg-slate-50 hover:bg-indigo-50 border border-slate-200 hover:border-indigo-300 rounded-xl text-left transition group"
                  >
                    <div className="font-semibold text-slate-800 group-hover:text-indigo-700">{label}</div>
                    <div className="text-[11px] text-slate-500">{desc}</div>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  const canUpload = ['ADMIN', 'OPERATOR'].includes(user.role_name);
  const canReview = ['ADMIN', 'REVIEWER'].includes(user.role_name);
  const canAudit = ['ADMIN', 'REVIEWER'].includes(user.role_name);

  const approvedCount = stats.by_status?.APPROVED || 0;
  const needsFixCount = stats.by_status?.NEEDS_CORRECTION || 0;
  const pendingReviewCount = (stats.by_status?.UNDER_REVIEW || 0) + (stats.by_status?.PENDING_REVIEW || 0) + (stats.by_status?.READY_FOR_REVIEW || 0);

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      {/* Top Navbar */}
      <header className="bg-slate-900 text-white px-6 py-3.5 flex items-center justify-between shadow-md sticky top-0 z-20">
        <div className="flex items-center gap-3">
          <div className="p-1.5 bg-indigo-500/20 border border-indigo-400/30 rounded-lg">
            <Shield className="w-5 h-5 text-indigo-400" />
          </div>
          <div>
            <span className="font-bold tracking-tight text-lg">ILRDVS</span>
            <span className="ml-2.5 text-xs text-slate-400 hidden sm:inline border-l border-slate-700 pl-2.5">
              Intelligent Land Record Digitisation & Validation
            </span>
          </div>
        </div>
        <div className="flex items-center gap-4">
          <div className="text-right text-xs hidden sm:block">
            <div className="font-semibold text-slate-100">{user.full_name}</div>
            <div className="text-indigo-300 font-medium">{user.role_name}</div>
          </div>
          <button
            onClick={handleLogout}
            className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-lg text-xs font-medium transition"
          >
            <LogOut className="w-3.5 h-3.5" /> Logout
          </button>
        </div>
      </header>

      {/* Navigation Tabs */}
      <nav className="bg-white border-b border-slate-200 px-6 flex gap-1 overflow-x-auto shadow-xs">
        <button
          onClick={() => setTab('records')}
          className={`px-4 py-3.5 text-sm font-medium border-b-2 flex items-center gap-2 transition ${
            tab === 'records' ? 'border-indigo-600 text-indigo-600' : 'border-transparent text-slate-600 hover:text-slate-900'
          }`}
        >
          <FileText className="w-4 h-4" /> Dashboard & Records
        </button>
        {canUpload && (
          <button
            onClick={() => setTab('upload')}
            className={`px-4 py-3.5 text-sm font-medium border-b-2 flex items-center gap-2 transition ${
              tab === 'upload' ? 'border-indigo-600 text-indigo-600' : 'border-transparent text-slate-600 hover:text-slate-900'
            }`}
          >
            <Upload className="w-4 h-4" /> Upload & OCR
          </button>
        )}
        {selectedRecord && (
          <button
            onClick={() => setTab('editor')}
            className={`px-4 py-3.5 text-sm font-medium border-b-2 flex items-center gap-2 transition ${
              tab === 'editor' ? 'border-indigo-600 text-indigo-600' : 'border-transparent text-slate-600 hover:text-slate-900'
            }`}
          >
            <Eye className="w-4 h-4" /> Record Editor
          </button>
        )}
        {canAudit && (
          <button
            onClick={() => { setTab('audit'); loadAudit(); }}
            className={`px-4 py-3.5 text-sm font-medium border-b-2 flex items-center gap-2 transition ${
              tab === 'audit' ? 'border-indigo-600 text-indigo-600' : 'border-transparent text-slate-600 hover:text-slate-900'
            }`}
          >
            <ClipboardList className="w-4 h-4" /> Audit Trail
          </button>
        )}
      </nav>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-6 space-y-6">
        {toast && (
          <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm flex items-center gap-2.5 shadow-xs">
            <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0" /> {toast}
          </div>
        )}
        {error && (
          <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center justify-between shadow-xs">
            <span className="flex items-center gap-2"><XCircle className="w-4 h-4 shrink-0" /> {error}</span>
            <button onClick={() => setError('')} className="text-xs font-semibold underline">Dismiss</button>
          </div>
        )}

        {/* ==================== RECORDS & KPI DASHBOARD ==================== */}
        {tab === 'records' && (
          <div className="space-y-6">
            {/* KPI Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-xs flex items-center justify-between">
                <div>
                  <p className="text-xs font-medium text-slate-500 uppercase">Total Records</p>
                  <p className="text-2xl font-bold text-slate-900 mt-1">{stats.total_records}</p>
                </div>
                <div className="p-3 bg-indigo-50 text-indigo-600 rounded-xl"><FileText className="w-5 h-5" /></div>
              </div>
              <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-xs flex items-center justify-between">
                <div>
                  <p className="text-xs font-medium text-slate-500 uppercase">Approved</p>
                  <p className="text-2xl font-bold text-emerald-600 mt-1">{approvedCount}</p>
                </div>
                <div className="p-3 bg-emerald-50 text-emerald-600 rounded-xl"><FileCheck className="w-5 h-5" /></div>
              </div>
              <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-xs flex items-center justify-between">
                <div>
                  <p className="text-xs font-medium text-slate-500 uppercase">In Review Queue</p>
                  <p className="text-2xl font-bold text-amber-600 mt-1">{pendingReviewCount}</p>
                </div>
                <div className="p-3 bg-amber-50 text-amber-600 rounded-xl"><Clock className="w-5 h-5" /></div>
              </div>
              <div className="bg-white p-5 rounded-2xl border border-slate-200/80 shadow-xs flex items-center justify-between">
                <div>
                  <p className="text-xs font-medium text-slate-500 uppercase">Needs Correction</p>
                  <p className="text-2xl font-bold text-rose-600 mt-1">{needsFixCount}</p>
                </div>
                <div className="p-3 bg-rose-50 text-rose-600 rounded-xl"><AlertOctagon className="w-5 h-5" /></div>
              </div>
            </div>

            {/* Search & Filter Bar */}
            <div className="flex flex-wrap gap-3 items-center justify-between bg-white p-4 rounded-2xl border border-slate-200/80 shadow-xs">
              <div className="relative flex-1 min-w-[240px]">
                <Search className="w-4 h-4 absolute left-3.5 top-3 text-slate-400" />
                <input
                  type="text"
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                  placeholder="Search by Parcel Ref, Party Name, or Locality..."
                  className="w-full pl-10 pr-4 py-2 text-sm border border-slate-300 rounded-xl outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="px-3.5 py-2 text-sm border border-slate-300 rounded-xl bg-white outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">All Statuses</option>
                {Object.keys(STATUS_BADGE).map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
              <button
                onClick={loadData}
                className="p-2.5 border border-slate-300 rounded-xl hover:bg-slate-50 transition"
                title="Refresh"
              >
                <RefreshCw className="w-4 h-4 text-slate-600" />
              </button>
            </div>

            {/* Records Table */}
            <div className="bg-white rounded-2xl border border-slate-200/80 overflow-hidden shadow-xs">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50/80 border-b border-slate-200 text-slate-600 font-semibold text-xs uppercase tracking-wider">
                    <tr>
                      <th className="px-5 py-3.5">Parcel Ref</th>
                      <th className="px-5 py-3.5">Recorded Party</th>
                      <th className="px-5 py-3.5">Locality</th>
                      <th className="px-5 py-3.5">Area</th>
                      <th className="px-5 py-3.5">Status</th>
                      <th className="px-5 py-3.5 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {records.map((r) => (
                      <tr key={r.record_id} className="hover:bg-slate-50/80 transition">
                        <td className="px-5 py-3.5 font-mono font-semibold text-slate-900">{r.parcel_reference || '—'}</td>
                        <td className="px-5 py-3.5 text-slate-700">{r.recorded_party_name || '—'}</td>
                        <td className="px-5 py-3.5 text-slate-600">{r.locality_code || '—'}</td>
                        <td className="px-5 py-3.5 text-slate-700">{r.area_value ? `${r.area_value} ${r.area_unit || ''}` : '—'}</td>
                        <td className="px-5 py-3.5">
                          <span className={`px-2.5 py-1 rounded-full text-xs font-semibold border ${STATUS_BADGE[r.record_status] || 'bg-slate-100'}`}>
                            {r.record_status}
                          </span>
                        </td>
                        <td className="px-5 py-3.5 text-right">
                          <button
                            onClick={() => openRecord(r)}
                            className="px-3 py-1.5 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-semibold rounded-lg text-xs transition"
                          >
                            Open
                          </button>
                        </td>
                      </tr>
                    ))}
                    {records.length === 0 && (
                      <tr>
                        <td colSpan="6" className="px-5 py-12 text-center text-slate-400">
                          No land records found matching your criteria.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* ==================== UPLOAD & OCR TAB ==================== */}
        {tab === 'upload' && canUpload && (
          <div className="max-w-2xl mx-auto bg-white p-8 rounded-2xl border border-slate-200/80 shadow-xs">
            <div className="flex items-center gap-3 mb-2">
              <div className="p-2.5 bg-indigo-50 text-indigo-600 rounded-xl"><Upload className="w-5 h-5" /></div>
              <div>
                <h2 className="text-xl font-bold text-slate-900">Upload Land Record Document</h2>
                <p className="text-xs text-slate-500">Accepted: PDF, PNG, JPEG, TIFF (max 10 MB). OCR & validation run automatically.</p>
              </div>
            </div>

            <form onSubmit={handleUploadAndProcess} className="space-y-5 mt-6">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1.5">Document Category</label>
                  <select
                    value={docType}
                    onChange={(e) => setDocType(e.target.value)}
                    className="w-full px-3.5 py-2.5 border border-slate-300 rounded-xl bg-white text-sm outline-none focus:ring-2 focus:ring-indigo-500"
                  >
                    <option value="DEED">Sale / Title Deed</option>
                    <option value="MUTATION">Mutation Order</option>
                    <option value="REGISTER">Textual Register</option>
                    <option value="TAX_RECEIPT">Revenue / Tax Receipt</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1.5">Source Reference (Optional)</label>
                  <input
                    type="text"
                    value={sourceRef}
                    onChange={(e) => setSourceRef(e.target.value)}
                    placeholder="e.g. REG-2026-041"
                    className="w-full px-3.5 py-2.5 border border-slate-300 rounded-xl text-sm outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>
              </div>

              <div className="border-2 border-dashed border-slate-300 hover:border-indigo-400 rounded-2xl p-8 text-center transition bg-slate-50/50">
                <Upload className="w-8 h-8 text-slate-400 mx-auto mb-3" />
                <label className="cursor-pointer">
                  <span className="text-sm font-semibold text-indigo-600 hover:text-indigo-700">Choose a file</span>
                  <span className="text-sm text-slate-500"> or drag and drop</span>
                  <input
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff"
                    onChange={(e) => setUploadFile(e.target.files[0])}
                    required
                    className="hidden"
                  />
                </label>
                {uploadFile && (
                  <div className="mt-3 inline-flex items-center gap-2 px-3 py-1.5 bg-indigo-50 text-indigo-700 rounded-lg text-xs font-medium">
                    <FileText className="w-3.5 h-3.5" /> {uploadFile.name} ({Math.round(uploadFile.size / 1024)} KB)
                  </div>
                )}
              </div>

              <button
                type="submit"
                disabled={uploading || !uploadFile}
                className="w-full py-3 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold rounded-xl transition shadow-sm"
              >
                {uploading ? 'Processing OCR & Running Validation...' : 'Upload & Run OCR'}
              </button>
            </form>
          </div>
        )}

        {/* ==================== SIDE-BY-SIDE OCR & RECORD EDITOR ==================== */}
        {tab === 'editor' && selectedRecord && (
          <div className="space-y-4">
            <button
              onClick={() => setTab('records')}
              className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
            >
              <ArrowLeft className="w-4 h-4" /> Back to Records
            </button>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Left: OCR Preview & Validation */}
              <div className="space-y-5">
                <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-xs">
                  <div className="flex items-center justify-between mb-3">
                    <h3 className="font-bold text-slate-900">Source OCR Output</h3>
                    {docMeta?.ocr_confidence !== null && (
                      <span className="text-xs px-3 py-1 rounded-full bg-indigo-50 text-indigo-700 font-semibold">
                        Confidence: {Math.round((docMeta?.ocr_confidence || 0) * 100)}% ({docMeta?.ocr_engine})
                      </span>
                    )}
                  </div>
                  <pre className="bg-slate-900 text-slate-100 p-4 rounded-xl text-xs overflow-auto max-h-64 whitespace-pre-wrap font-mono leading-relaxed">
                    {docMeta?.ocr_raw_text || 'No OCR text available.'}
                  </pre>
                </div>

                <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-xs">
                  <h3 className="font-bold text-slate-900 mb-3">Validation Results</h3>
                  <div className="space-y-2.5">
                    {selectedRecord.validation_results?.map((v) => (
                      <div
                        key={v.result_id}
                        className={`p-3.5 rounded-xl text-xs flex items-start gap-2.5 border ${
                          v.severity === 'FAIL' ? 'bg-rose-50 border-rose-200 text-rose-800' :
                          v.severity === 'WARNING' ? 'bg-amber-50 border-amber-200 text-amber-800' :
                          'bg-emerald-50 border-emerald-200 text-emerald-800'
                        }`}
                      >
                        {v.severity === 'FAIL' && <XCircle className="w-4 h-4 shrink-0 mt-0.5" />}
                        {v.severity === 'WARNING' && <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />}
                        {v.severity === 'PASS' && <CheckCircle className="w-4 h-4 shrink-0 mt-0.5" />}
                        <div>
                          <span className="font-bold">[{v.rule_category}]</span> {v.message}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {duplicates.length > 0 && (
                  <div className="bg-white p-6 rounded-2xl border border-amber-300 shadow-xs">
                    <h3 className="font-bold text-amber-900 mb-3">Potential Duplicate Candidates</h3>
                    <div className="space-y-2.5">
                      {duplicates.map((d) => (
                        <div key={d.candidate_id} className="p-3.5 bg-amber-50 border border-amber-200 rounded-xl text-xs">
                          <div className="font-bold text-amber-900">
                            Similarity: {Math.round(d.similarity_score * 100)}% — {d.reason}
                          </div>
                          <div className="text-amber-700 mt-1">
                            Matched ID: {d.matched_record_id.slice(0, 8)}... • Resolution: {d.resolution}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Right: Record Editor & Review */}
              <div className="bg-white p-6 rounded-2xl border border-slate-200/80 shadow-xs space-y-5 h-fit">
                <div className="flex items-center justify-between pb-4 border-b border-slate-100">
                  <h3 className="font-bold text-slate-900 text-lg">Structured Land Record</h3>
                  <span className={`px-3 py-1 rounded-full text-xs font-semibold border ${STATUS_BADGE[selectedRecord.record_status]}`}>
                    {selectedRecord.record_status}
                  </span>
                </div>

                <form onSubmit={handleSaveRecord} className="space-y-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 mb-1.5">Parcel Reference (Khasra / Plot No.)</label>
                    <input
                      type="text"
                      value={editForm.parcel_reference}
                      onChange={(e) => setEditForm({ ...editForm, parcel_reference: e.target.value })}
                      disabled={!canUpload || selectedRecord.record_status === 'APPROVED'}
                      className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-50"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 mb-1.5">Recorded Party Name</label>
                    <input
                      type="text"
                      value={editForm.recorded_party_name}
                      onChange={(e) => setEditForm({ ...editForm, recorded_party_name: e.target.value })}
                      disabled={!canUpload || selectedRecord.record_status === 'APPROVED'}
                      className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-50"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-semibold text-slate-600 mb-1.5">Locality Code</label>
                      <select
                        value={editForm.locality_code}
                        onChange={(e) => setEditForm({ ...editForm, locality_code: e.target.value })}
                        disabled={!canUpload || selectedRecord.record_status === 'APPROVED'}
                        className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl bg-white outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-50"
                      >
                        <option value="">Select Locality</option>
                        {localities.map((l) => (
                          <option key={l.locality_code} value={l.locality_code}>
                            {l.locality_code} ({l.locality_name})
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-600 mb-1.5">Document Date</label>
                      <input
                        type="date"
                        value={editForm.document_date}
                        onChange={(e) => setEditForm({ ...editForm, document_date: e.target.value })}
                        disabled={!canUpload || selectedRecord.record_status === 'APPROVED'}
                        className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-50"
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-semibold text-slate-600 mb-1.5">Area Value</label>
                      <input
                        type="number"
                        step="0.01"
                        value={editForm.area_value}
                        onChange={(e) => setEditForm({ ...editForm, area_value: e.target.value })}
                        disabled={!canUpload || selectedRecord.record_status === 'APPROVED'}
                        className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-50"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-600 mb-1.5">Area Unit</label>
                      <select
                        value={editForm.area_unit}
                        onChange={(e) => setEditForm({ ...editForm, area_unit: e.target.value })}
                        disabled={!canUpload || selectedRecord.record_status === 'APPROVED'}
                        className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl bg-white outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-50"
                      >
                        {['Acres', 'Hectares', 'SqMeters', 'SqFeet', 'Kanal', 'Marla'].map((u) => (
                          <option key={u} value={u}>{u}</option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {canUpload && selectedRecord.record_status !== 'APPROVED' && (
                    <div className="flex gap-3 pt-2">
                      <button
                        type="submit"
                        className="flex-1 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold rounded-xl transition shadow-xs"
                      >
                        Save & Re-validate
                      </button>
                      <button
                        type="button"
                        onClick={handleSubmitForReview}
                        className="flex items-center gap-1.5 px-5 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-semibold rounded-xl transition shadow-xs"
                      >
                        <Send className="w-4 h-4" /> Submit
                      </button>
                    </div>
                  )}
                </form>

                {canReview && selectedRecord.record_status !== 'APPROVED' && (
                  <div className="pt-5 border-t border-slate-200 space-y-3">
                    <h4 className="font-bold text-sm text-slate-800">Reviewer Decision</h4>
                    <textarea
                      value={reviewComment}
                      onChange={(e) => setReviewComment(e.target.value)}
                      placeholder="Enter verification comments..."
                      rows={2}
                      className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-xl outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                    <div className="grid grid-cols-3 gap-2.5">
                      <button
                        onClick={() => handleDecision('APPROVED')}
                        className="py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold rounded-xl transition"
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => handleDecision('RETURNED')}
                        className="py-2.5 bg-amber-500 hover:bg-amber-600 text-white text-xs font-semibold rounded-xl transition"
                      >
                        Return
                      </button>
                      <button
                        onClick={() => handleDecision('REJECTED')}
                        className="py-2.5 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-xl transition"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* ==================== AUDIT TRAIL TAB ==================== */}
        {tab === 'audit' && canAudit && (
          <div className="bg-white rounded-2xl border border-slate-200/80 overflow-hidden shadow-xs">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="font-bold text-slate-900">System Audit Trail</h3>
              <button onClick={loadAudit} className="text-xs font-semibold text-indigo-600 hover:text-indigo-800">
                Refresh
              </button>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold uppercase tracking-wider">
                  <tr>
                    <th className="px-5 py-3">Timestamp</th>
                    <th className="px-5 py-3">User</th>
                    <th className="px-5 py-3">Action</th>
                    <th className="px-5 py-3">Entity</th>
                    <th className="px-5 py-3">Outcome</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {auditLogs.map((a) => (
                    <tr key={a.audit_id} className="hover:bg-slate-50">
                      <td className="px-5 py-3 text-slate-500">{new Date(a.timestamp).toLocaleString()}</td>
                      <td className="px-5 py-3 font-semibold text-slate-800">{a.username || 'system'}</td>
                      <td className="px-5 py-3 font-mono text-slate-700">{a.action}</td>
                      <td className="px-5 py-3 text-slate-600">{a.entity_type}</td>
                      <td className="px-5 py-3">
                        <span className={`px-2.5 py-0.5 rounded-full font-semibold ${a.outcome === 'DENIED' ? 'bg-rose-100 text-rose-700' : 'bg-emerald-100 text-emerald-700'}`}>
                          {a.outcome}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
