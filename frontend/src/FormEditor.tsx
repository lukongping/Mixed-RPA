import { useState, useEffect, useRef } from 'react';
import type { FieldSchema } from './nodeSchemas';

function getByPath(obj: any, path: string): any {
  return path.split('.').reduce((acc, key) => acc?.[key], obj);
}

function setByPath(obj: any, path: string, value: any): any {
  const keys = path.split('.');
  const result = JSON.parse(JSON.stringify(obj ?? {}));
  let current = result;
  for (let i = 0; i < keys.length - 1; i++) {
    if (current[keys[i]] == null) current[keys[i]] = {};
    current = current[keys[i]];
  }
  current[keys[keys.length - 1]] = value;
  return result;
}

interface FormEditorProps {
  schema: FieldSchema[];
  config: Record<string, any>;
  onChange: (config: Record<string, any>) => void;
  onPickFile?: (opts?: FieldSchema['fileOptions']) => Promise<string | null>;
}

export function FormEditor({ schema, config, onChange, onPickFile }: FormEditorProps) {
  // 每个 JSON 字段的本地编辑草稿：key -> 字符串草稿
  const [jsonDrafts, setJsonDrafts] = useState<Record<string, string>>({});
  const [jsonErrors, setJsonErrors] = useState<Record<string, string>>({});
  const prevConfigRef = useRef(config);

  // 当 config 外部变化时（如导入工作流），同步草稿
  useEffect(() => {
    const drafts: Record<string, string> = {};
    for (const field of schema) {
      if (!isJsonField(field)) continue;
      const raw = getByPath(config, field.key);
      if (raw !== undefined && raw !== null && typeof raw === 'object') {
        drafts[field.key] = JSON.stringify(raw, null, 2);
      } else if (raw !== undefined && raw !== null) {
        drafts[field.key] = String(raw);
      }
    }
    setJsonDrafts(prev => ({ ...drafts }));
    setJsonErrors({});
    prevConfigRef.current = config;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config]);

  const updateField = (key: string, value: any) => {
    const next = setByPath(config, key, value);
    onChange(next);
  };

  const isJsonField = (field: FieldSchema): boolean => {
    const label = field.label || '';
    return label.includes('JSON') || label.includes('(JSON)') || label.includes('(JSON');
  };

  // JSON 字段：实时更新草稿（不提交到 config）
  const handleJsonDraft = (key: string, draft: string) => {
    setJsonDrafts(prev => ({ ...prev, [key]: draft }));
    // 只有合法 JSON 才清错误提示
    try {
      JSON.parse(draft);
      setJsonErrors(prev => {
        if (!prev[key]) return prev;
        const next = { ...prev };
        delete next[key];
        return next;
      });
    } catch {
      setJsonErrors(prev => ({ ...prev, [key]: 'JSON 格式错误，请检查括号和引号' }));
    }
  };

  // JSON 字段：失焦时提交到 config
  const handleJsonCommit = (key: string) => {
    const draft = jsonDrafts[key];
    if (draft === undefined) return;
    try {
      const parsed = JSON.parse(draft);
      updateField(key, parsed);
      setJsonErrors(prev => {
        if (!prev[key]) return prev;
        const next = { ...prev };
        delete next[key];
        return next;
      });
    } catch {
      // JSON 不合法，保留草稿，显示错误
      setJsonErrors(prev => ({ ...prev, [key]: 'JSON 格式错误，请检查括号和引号' }));
    }
  };

  const visibleFields = schema.filter(f => !f.showWhen || f.showWhen(config ?? {}));

  if (visibleFields.length === 0) {
    return <p className="hint">此节点无需额外配置。</p>;
  }

  return (
    <div className="form-editor">
      {visibleFields.map((field, idx) => {
        const rawValue = getByPath(config, field.key);
        const hasValue = rawValue !== undefined && rawValue !== null;
        const isJson = isJsonField(field);

        // 计算显示值
        let displayValue: any;
        if (isJson && jsonDrafts[field.key] !== undefined) {
          // JSON 字段：使用本地草稿（正在编辑中）
          displayValue = jsonDrafts[field.key];
        } else if (!hasValue) {
          displayValue = field.defaultValue ?? '';
        } else if (isJson && typeof rawValue === 'object') {
          displayValue = JSON.stringify(rawValue, null, 2);
        } else {
          displayValue = rawValue;
        }

        const jsonError = jsonErrors[field.key];

        return (
          <div className="form-field" key={`${field.key}-${idx}`}>
            <label className="form-label">
              {field.label}
              {field.type !== 'checkbox' && <span className="form-required-hint" />}
            </label>

            {field.type === 'text' && (
              <input
                type="text"
                className="form-input"
                placeholder={field.placeholder}
                value={String(displayValue ?? '')}
                onChange={e => updateField(field.key, e.target.value)}
              />
            )}

            {field.type === 'file' && (
              <div className="form-file-input">
                <input
                  type="text"
                  className="form-input"
                  placeholder={field.placeholder}
                  value={String(displayValue ?? '')}
                  onChange={e => updateField(field.key, e.target.value)}
                />
                <button
                  type="button"
                  onClick={async () => {
                    if (!onPickFile) return;
                    const picked = await onPickFile(field.fileOptions);
                    if (picked) updateField(field.key, picked);
                  }}
                >
                  选择...
                </button>
              </div>
            )}

            {field.type === 'number' && (
              <input
                type="number"
                className="form-input"
                placeholder={field.placeholder}
                value={displayValue as any}
                onChange={e => {
                  const v = e.target.value === '' ? '' : Number(e.target.value);
                  updateField(field.key, isNaN(v as number) ? e.target.value : v);
                }}
              />
            )}

            {field.type === 'textarea' && isJson && (
              <>
                <textarea
                  className="form-textarea"
                  placeholder={field.placeholder}
                  value={String(displayValue ?? '')}
                  onChange={e => handleJsonDraft(field.key, e.target.value)}
                  onBlur={() => handleJsonCommit(field.key)}
                  rows={6}
                  style={{
                    borderColor: jsonError ? '#e74c3c' : undefined,
                    outlineColor: jsonError ? '#e74c3c' : undefined,
                  }}
                />
                {jsonError && (
                  <small style={{ color: '#e74c3c', display: 'block', marginTop: '4px' }}>
                    ⚠ {jsonError}
                  </small>
                )}
              </>
            )}

            {field.type === 'textarea' && !isJson && (
              <textarea
                className="form-textarea"
                placeholder={field.placeholder}
                value={String(displayValue ?? '')}
                onChange={e => updateField(field.key, e.target.value)}
                rows={3}
              />
            )}

            {field.type === 'select' && (
              <select
                className="form-select"
                value={String(displayValue ?? '')}
                onChange={e => updateField(field.key, e.target.value)}
              >
                {field.options?.map(opt => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            )}

            {field.type === 'checkbox' && (
              <label className="form-checkbox">
                <input
                  type="checkbox"
                  checked={Boolean(displayValue)}
                  onChange={e => updateField(field.key, e.target.checked)}
                />
                <span>{field.hint || field.label}</span>
              </label>
            )}

            {field.type !== 'checkbox' && field.hint && !jsonError && (
              <small className="form-hint">{field.hint}</small>
            )}
          </div>
        );
      })}
    </div>
  );
}
