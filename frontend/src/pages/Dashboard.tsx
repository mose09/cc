import React, { useEffect, useState } from 'react'
import { apiFetch } from '../api'

interface Stats {
  source_count: number
  indexed_chunks: number
  tenant: string
}

interface QueryLog {
  timestamp: string
  query_text: string
  sql?: string
  success: boolean
  error?: string
}

type TabType = 'overview' | 'metrics' | 'logs'

export default function Dashboard(){
  const [activeTab, setActiveTab] = useState<TabType>('overview')
  const [stats, setStats] = useState<Stats | null>(null)
  const [logs, setLogs] = useState<QueryLog[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    loadStats()
    loadLogs()
  }, [])

  async function loadStats() {
    try {
      setLoading(true)
      setError(null)
      const res = await apiFetch('/stats')
      if (!res.ok) {
        throw new Error(`Failed to load stats: ${res.status}`)
      }
      const data = await res.json()
      setStats(data)
    } catch (err) {
      console.error('Error loading stats:', err)
      setError(err instanceof Error ? err.message : 'Failed to load stats')
    } finally {
      setLoading(false)
    }
  }

  async function loadLogs() {
    try {
      const res = await apiFetch('/query-logs?limit=10')
      if (!res.ok) {
        console.error('Failed to load logs:', res.status)
        return
      }
      const data = await res.json()
      setLogs(data.logs || [])
    } catch (err) {
      console.error('Error loading logs:', err)
    }
  }

  function refresh() {
    loadStats()
    loadLogs()
  }

  return (
    <div>
      <h1>메인(모니터링)</h1>

      {/* Tab Navigation */}
      <section className="section-card">
        <div style={{ display: 'flex', gap: '8px', borderBottom: '2px solid var(--border-color)', marginBottom: '24px' }}>
          <button
            onClick={() => setActiveTab('overview')}
            style={{
              padding: '12px 24px',
              background: activeTab === 'overview' ? 'var(--primary-color)' : 'transparent',
              color: activeTab === 'overview' ? 'white' : 'var(--text-primary)',
              border: 'none',
              borderBottom: activeTab === 'overview' ? '3px solid var(--primary-color)' : '3px solid transparent',
              cursor: 'pointer',
              fontWeight: activeTab === 'overview' ? '600' : '400',
              fontSize: '15px',
              transition: 'all 0.2s',
              borderRadius: '4px 4px 0 0'
            }}
          >
            개요
          </button>
          <button
            onClick={() => setActiveTab('metrics')}
            style={{
              padding: '12px 24px',
              background: activeTab === 'metrics' ? 'var(--primary-color)' : 'transparent',
              color: activeTab === 'metrics' ? 'white' : 'var(--text-primary)',
              border: 'none',
              borderBottom: activeTab === 'metrics' ? '3px solid var(--primary-color)' : '3px solid transparent',
              cursor: 'pointer',
              fontWeight: activeTab === 'metrics' ? '600' : '400',
              fontSize: '15px',
              transition: 'all 0.2s',
              borderRadius: '4px 4px 0 0'
            }}
          >
            백엔드 지표
          </button>
          <button
            onClick={() => setActiveTab('logs')}
            style={{
              padding: '12px 24px',
              background: activeTab === 'logs' ? 'var(--primary-color)' : 'transparent',
              color: activeTab === 'logs' ? 'white' : 'var(--text-primary)',
              border: 'none',
              borderBottom: activeTab === 'logs' ? '3px solid var(--primary-color)' : '3px solid transparent',
              cursor: 'pointer',
              fontWeight: activeTab === 'logs' ? '600' : '400',
              fontSize: '15px',
              transition: 'all 0.2s',
              borderRadius: '4px 4px 0 0'
            }}
          >
            백엔드 로그
          </button>
        </div>

        {/* Overview Tab */}
        {activeTab === 'overview' && (
        <div>
        <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px'}}>
          <h3 style={{margin: 0}}>시스템 상태</h3>
          <button
            onClick={refresh}
            disabled={loading}
            style={{
              padding: '8px 16px',
              background: 'var(--primary-color)',
              color: 'white',
              border: 'none',
              borderRadius: '6px',
              cursor: loading ? 'not-allowed' : 'pointer',
              opacity: loading ? 0.6 : 1
            }}
          >
            {loading ? '새로고침 중...' : '새로고침'}
          </button>
        </div>
        {error && (
          <div style={{
            padding: '12px',
            background: 'var(--warning-bg)',
            border: '1px solid var(--warning-border)',
            borderRadius: '8px',
            color: 'var(--warning-text)',
            marginBottom: '16px'
          }}>
            {error}
          </div>
        )}
        <div style={{display:'grid', gap:'16px'}}>
          <div style={{
            display:'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
            gap:'16px'
          }}>
            <div style={{
              padding:'24px',
              background:'var(--bg-gray)',
              borderRadius:'8px',
              textAlign:'center'
            }}>
              <div style={{fontSize:'32px', fontWeight:'500', color:'var(--primary-color)'}}>
                {loading ? '...' : stats?.source_count ?? 0}
              </div>
              <div style={{color:'var(--text-gray)'}}>소스 등록 수</div>
              <div style={{fontSize:'12px', color:'var(--text-gray)', marginTop:'4px'}}>
                {stats?.tenant ? `(${stats.tenant})` : '(테넌트 스코프)'}
              </div>
            </div>

            <div style={{
              padding:'24px',
              background:'var(--bg-gray)',
              borderRadius:'8px',
              textAlign:'center'
            }}>
              <div style={{fontSize:'32px', fontWeight:'500', color:'var(--primary-color)'}}>
                {loading ? '...' : stats?.indexed_chunks ?? 0}
              </div>
              <div style={{color:'var(--text-gray)'}}>인덱싱된 스키마 청크 수</div>
              <div style={{fontSize:'12px', color:'var(--text-gray)', marginTop:'4px'}}>
                (벡터 스토어)
              </div>
            </div>
          </div>
          
          <div style={{
            padding:'16px',
            background:'var(--bg-gray)',
            borderRadius:'8px'
          }}>
            <h4 style={{marginBottom:'12px', color:'var(--text-gray)'}}>최근 질의 로그</h4>
            {logs.length === 0 ? (
              <div style={{
                color:'var(--text-gray)',
                textAlign:'center',
                padding:'32px 0'
              }}>
                아직 질의 내역이 없습니다
              </div>
            ) : (
              <div style={{maxHeight: '300px', overflow: 'auto'}}>
                {logs.map((log, idx) => (
                  <div key={idx} style={{
                    padding: '12px',
                    marginBottom: '8px',
                    background: 'white',
                    borderRadius: '6px',
                    border: '1px solid var(--border-color)'
                  }}>
                    <div style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      marginBottom: '8px'
                    }}>
                      <div style={{
                        fontSize: '13px',
                        fontWeight: '500',
                        color: log.success ? 'var(--success-color)' : 'var(--error-color)'
                      }}>
                        {log.success ? '✓ 성공' : '✗ 실패'}
                      </div>
                      <div style={{fontSize: '11px', color: 'var(--text-gray)'}}>
                        {new Date(log.timestamp).toLocaleString('ko-KR')}
                      </div>
                    </div>
                    <div style={{
                      fontSize: '13px',
                      marginBottom: '4px',
                      color: 'var(--text-primary)'
                    }}>
                      {log.query_text}
                    </div>
                    {log.error && (
                      <div style={{
                        fontSize: '12px',
                        color: 'var(--error-color)',
                        marginTop: '4px'
                      }}>
                        오류: {log.error}
                      </div>
                    )}
                    {log.sql && (
                      <details style={{marginTop: '8px'}}>
                        <summary style={{
                          fontSize: '11px',
                          color: 'var(--text-gray)',
                          cursor: 'pointer'
                        }}>
                          생성된 SQL 보기
                        </summary>
                        <pre style={{
                          fontSize: '11px',
                          marginTop: '4px',
                          padding: '8px',
                          background: 'var(--bg-light)',
                          borderRadius: '4px',
                          overflow: 'auto'
                        }}>
                          {log.sql}
                        </pre>
                      </details>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
        </div>
        )}

        {/* Metrics Tab */}
        {activeTab === 'metrics' && (
          <MetricsTab />
        )}

        {/* Logs Tab */}
        {activeTab === 'logs' && (
          <LogsTab />
        )}
      </section>
    </div>
  )
}

// Metrics Tab Component
function MetricsTab() {
  const [metrics, setMetrics] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    loadMetrics()
    const interval = setInterval(loadMetrics, 5000) // Auto-refresh every 5 seconds
    return () => clearInterval(interval)
  }, [])

  async function loadMetrics() {
    try {
      setLoading(true)
      setError(null)
      const res = await apiFetch('/metrics')
      if (!res.ok) {
        throw new Error(`Failed to load metrics: ${res.status}`)
      }
      const data = await res.json()
      setMetrics(data)
    } catch (err) {
      console.error('Error loading metrics:', err)
      setError(err instanceof Error ? err.message : 'Failed to load metrics')
    } finally {
      setLoading(false)
    }
  }

  if (error) {
    return (
      <div style={{
        padding: '24px',
        background: 'var(--warning-bg)',
        border: '1px solid var(--warning-border)',
        borderRadius: '8px',
        color: 'var(--warning-text)'
      }}>
        {error}
      </div>
    )
  }

  if (loading && !metrics) {
    return <div style={{ padding: '24px', textAlign: 'center' }}>로딩 중...</div>
  }

  return (
    <div style={{ display: 'grid', gap: '24px' }}>
      {/* System Resources */}
      <div>
        <h3 style={{ marginBottom: '16px' }}>시스템 리소스</h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '16px' }}>
          {/* CPU */}
          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)'
          }}>
            <div style={{ fontSize: '14px', color: 'var(--text-gray)', marginBottom: '8px' }}>
              CPU 사용률
            </div>
            <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px', marginBottom: '12px' }}>
              <div style={{ fontSize: '32px', fontWeight: '500', color: 'var(--primary-color)' }}>
                {metrics?.system?.cpu?.percent || 0}%
              </div>
              <div style={{ fontSize: '13px', color: 'var(--text-gray)' }}>
                ({metrics?.system?.cpu?.cores || 0} cores)
              </div>
            </div>
            <div style={{ 
              width: '100%', 
              height: '8px', 
              background: 'var(--bg-light)', 
              borderRadius: '4px', 
              overflow: 'hidden' 
            }}>
              <div style={{ 
                width: `${metrics?.system?.cpu?.percent || 0}%`, 
                height: '100%', 
                background: (metrics?.system?.cpu?.percent || 0) > 80 ? 'var(--error-color)' : 'var(--primary-color)',
                transition: 'width 0.3s'
              }} />
            </div>
          </div>

          {/* Memory */}
          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)'
          }}>
            <div style={{ fontSize: '14px', color: 'var(--text-gray)', marginBottom: '8px' }}>
              메모리 사용률
            </div>
            <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px', marginBottom: '12px' }}>
              <div style={{ fontSize: '32px', fontWeight: '500', color: 'var(--primary-color)' }}>
                {metrics?.system?.memory?.percent || 0}%
              </div>
              <div style={{ fontSize: '13px', color: 'var(--text-gray)' }}>
                {metrics?.system?.memory?.used_gb || 0}GB / {metrics?.system?.memory?.total_gb || 0}GB
              </div>
            </div>
            <div style={{ 
              width: '100%', 
              height: '8px', 
              background: 'var(--bg-light)', 
              borderRadius: '4px', 
              overflow: 'hidden' 
            }}>
              <div style={{ 
                width: `${metrics?.system?.memory?.percent || 0}%`, 
                height: '100%', 
                background: (metrics?.system?.memory?.percent || 0) > 80 ? 'var(--error-color)' : 'var(--primary-color)',
                transition: 'width 0.3s'
              }} />
            </div>
          </div>

          {/* Disk */}
          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)'
          }}>
            <div style={{ fontSize: '14px', color: 'var(--text-gray)', marginBottom: '8px' }}>
              디스크 사용률
            </div>
            <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px', marginBottom: '12px' }}>
              <div style={{ fontSize: '32px', fontWeight: '500', color: 'var(--primary-color)' }}>
                {metrics?.system?.disk?.percent || 0}%
              </div>
              <div style={{ fontSize: '13px', color: 'var(--text-gray)' }}>
                {metrics?.system?.disk?.used_gb || 0}GB / {metrics?.system?.disk?.total_gb || 0}GB
              </div>
            </div>
            <div style={{ 
              width: '100%', 
              height: '8px', 
              background: 'var(--bg-light)', 
              borderRadius: '4px', 
              overflow: 'hidden' 
            }}>
              <div style={{ 
                width: `${metrics?.system?.disk?.percent || 0}%`, 
                height: '100%', 
                background: (metrics?.system?.disk?.percent || 0) > 80 ? 'var(--error-color)' : 'var(--primary-color)',
                transition: 'width 0.3s'
              }} />
            </div>
          </div>
        </div>
      </div>

      {/* API Statistics */}
      <div>
        <h3 style={{ marginBottom: '16px' }}>API 호출 통계</h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '16px' }}>
          {/* Last 1 hour */}
          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)'
          }}>
            <div style={{ fontSize: '13px', color: 'var(--text-gray)', marginBottom: '8px' }}>
              최근 1시간
            </div>
            <div style={{ fontSize: '24px', fontWeight: '500', color: 'var(--primary-color)', marginBottom: '4px' }}>
              {metrics?.api?.last_1h?.total_requests || 0}
            </div>
            <div style={{ fontSize: '12px', color: 'var(--text-gray)' }}>
              성공률: {metrics?.api?.last_1h?.success_rate || 0}%
            </div>
          </div>

          {/* Last 24 hours */}
          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)'
          }}>
            <div style={{ fontSize: '13px', color: 'var(--text-gray)', marginBottom: '8px' }}>
              최근 24시간
            </div>
            <div style={{ fontSize: '24px', fontWeight: '500', color: 'var(--primary-color)', marginBottom: '4px' }}>
              {metrics?.api?.last_24h?.total_requests || 0}
            </div>
            <div style={{ fontSize: '12px', color: 'var(--text-gray)' }}>
              성공률: {metrics?.api?.last_24h?.success_rate || 0}%
            </div>
          </div>

          {/* Total */}
          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)'
          }}>
            <div style={{ fontSize: '13px', color: 'var(--text-gray)', marginBottom: '8px' }}>
              전체
            </div>
            <div style={{ fontSize: '24px', fontWeight: '500', color: 'var(--primary-color)', marginBottom: '4px' }}>
              {metrics?.api?.total?.total_requests || 0}
            </div>
            <div style={{ fontSize: '12px', color: 'var(--text-gray)' }}>
              성공률: {metrics?.api?.total?.success_rate || 0}%
            </div>
          </div>
        </div>
      </div>

      {/* LLM Statistics */}
      <div>
        <h3 style={{ marginBottom: '16px' }}>LLM 사용 통계</h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '16px' }}>
          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)'
          }}>
            <div style={{ fontSize: '13px', color: 'var(--text-gray)', marginBottom: '8px' }}>
              총 호출 횟수
            </div>
            <div style={{ fontSize: '24px', fontWeight: '500', color: 'var(--primary-color)' }}>
              {metrics?.llm?.total_calls || 0}
            </div>
          </div>

          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)'
          }}>
            <div style={{ fontSize: '13px', color: 'var(--text-gray)', marginBottom: '8px' }}>
              총 토큰 사용량
            </div>
            <div style={{ fontSize: '24px', fontWeight: '500', color: 'var(--primary-color)' }}>
              {(metrics?.llm?.total_tokens || 0).toLocaleString()}
            </div>
          </div>

          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)'
          }}>
            <div style={{ fontSize: '13px', color: 'var(--text-gray)', marginBottom: '8px' }}>
              예상 비용 (USD)
            </div>
            <div style={{ fontSize: '24px', fontWeight: '500', color: 'var(--primary-color)' }}>
              ${metrics?.llm?.total_cost_usd || 0}
            </div>
          </div>

          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)'
          }}>
            <div style={{ fontSize: '13px', color: 'var(--text-gray)', marginBottom: '8px' }}>
              평균 토큰/호출
            </div>
            <div style={{ fontSize: '24px', fontWeight: '500', color: 'var(--primary-color)' }}>
              {Math.round(metrics?.llm?.avg_tokens_per_call || 0)}
            </div>
          </div>
        </div>
      </div>

      {/* Database Status */}
      <div>
        <h3 style={{ marginBottom: '16px' }}>데이터베이스/벡터스토어 연결 상태</h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '16px' }}>
          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center'
          }}>
            <div>
              <div style={{ fontSize: '14px', fontWeight: '500', marginBottom: '4px' }}>
                Vector Store (ChromaDB)
              </div>
              <div style={{ fontSize: '12px', color: 'var(--text-gray)' }}>
                {metrics?.database?.vector_store?.message || 'Unknown'}
              </div>
            </div>
            <div style={{
              width: '12px',
              height: '12px',
              borderRadius: '50%',
              background: metrics?.database?.vector_store?.status === 'connected' 
                ? 'var(--success-color)' 
                : 'var(--error-color)'
            }} />
          </div>

          <div style={{
            padding: '20px',
            background: 'var(--bg-gray)',
            borderRadius: '8px',
            border: '1px solid var(--border-color)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center'
          }}>
            <div>
              <div style={{ fontSize: '14px', fontWeight: '500', marginBottom: '4px' }}>
                PostgreSQL (MCP)
              </div>
              <div style={{ fontSize: '12px', color: 'var(--text-gray)' }}>
                {metrics?.database?.postgresql?.message || 'Unknown'}
              </div>
            </div>
            <div style={{
              width: '12px',
              height: '12px',
              borderRadius: '50%',
              background: metrics?.database?.postgresql?.status === 'connected' 
                ? 'var(--success-color)' 
                : metrics?.database?.postgresql?.status === 'not_configured'
                ? 'var(--warning-color)'
                : 'var(--error-color)'
            }} />
          </div>
        </div>
      </div>

      {/* Auto-refresh indicator */}
      <div style={{ 
        fontSize: '12px', 
        color: 'var(--text-gray)', 
        textAlign: 'center',
        marginTop: '8px'
      }}>
        🔄 자동 새로고침 (5초마다) | 마지막 업데이트: {metrics?.timestamp ? new Date(metrics.timestamp).toLocaleTimeString('ko-KR') : '-'}
      </div>
    </div>
  )
}

// Logs Tab Component
function LogsTab() {
  const [logs, setLogs] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [limit, setLimit] = useState(100)
  const [level, setLevel] = useState('ALL')
  const [search, setSearch] = useState('')
  const [autoRefresh, setAutoRefresh] = useState(true)

  useEffect(() => {
    loadLogs()
    if (autoRefresh) {
      const interval = setInterval(loadLogs, 5000)
      return () => clearInterval(interval)
    }
  }, [limit, level, search, autoRefresh])

  async function loadLogs() {
    try {
      setLoading(true)
      setError(null)
      const params = new URLSearchParams()
      params.set('limit', limit.toString())
      if (level !== 'ALL') params.set('level', level)
      if (search) params.set('search', search)
      
      const res = await apiFetch(`/logs?${params.toString()}`)
      if (!res.ok) {
        throw new Error(`Failed to load logs: ${res.status}`)
      }
      const data = await res.json()
      setLogs(data.logs || [])
    } catch (err) {
      console.error('Error loading logs:', err)
      setError(err instanceof Error ? err.message : 'Failed to load logs')
    } finally {
      setLoading(false)
    }
  }

  const getLevelColor = (logLevel: string) => {
    switch (logLevel) {
      case 'INFO': return '#2196F3'
      case 'WARNING': return '#FF9800'
      case 'ERROR': return '#F44336'
      default: return 'var(--text-gray)'
    }
  }

  return (
    <div style={{ display: 'grid', gap: '16px' }}>
      {/* Controls - Single Row */}
      <div style={{
        display: 'flex',
        alignItems: 'flex-end',
        gap: '12px',
        padding: '16px',
        background: 'var(--bg-gray)',
        borderRadius: '8px',
        flexWrap: 'wrap'
      }}>
        {/* Log Level */}
        <div style={{ minWidth: '120px' }}>
          <label style={{ display: 'block', fontSize: '12px', marginBottom: '4px', color: 'var(--text-gray)' }}>
            로그 레벨
          </label>
          <select
            value={level}
            onChange={(e) => setLevel(e.target.value)}
            style={{
              width: '100%',
              padding: '8px',
              borderRadius: '4px',
              border: '1px solid var(--border-color)',
              fontSize: '13px'
            }}
          >
            <option value="ALL">전체</option>
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="ERROR">ERROR</option>
          </select>
        </div>

        {/* Limit */}
        <div style={{ minWidth: '100px' }}>
          <label style={{ display: 'block', fontSize: '12px', marginBottom: '4px', color: 'var(--text-gray)' }}>
            표시 개수
          </label>
          <input
            type="number"
            value={limit}
            onChange={(e) => setLimit(Math.min(500, Math.max(10, parseInt(e.target.value) || 100)))}
            min="10"
            max="500"
            step="10"
            style={{
              width: '100%',
              padding: '8px',
              borderRadius: '4px',
              border: '1px solid var(--border-color)',
              fontSize: '13px'
            }}
          />
        </div>

        {/* Search */}
        <div style={{ flex: 1, minWidth: '200px' }}>
          <label style={{ display: 'block', fontSize: '12px', marginBottom: '4px', color: 'var(--text-gray)' }}>
            검색
          </label>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="키워드 입력..."
            style={{
              width: '100%',
              padding: '8px',
              borderRadius: '4px',
              border: '1px solid var(--border-color)',
              fontSize: '13px'
            }}
          />
        </div>

        {/* Auto Refresh Checkbox */}
        <div style={{ display: 'flex', alignItems: 'center', paddingBottom: '2px' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer', whiteSpace: 'nowrap' }}>
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
              style={{ cursor: 'pointer' }}
            />
            <span style={{ fontSize: '13px' }}>자동 새로고침</span>
          </label>
        </div>

        {/* Manual Refresh Button */}
        <div>
          <button
            onClick={loadLogs}
            disabled={loading}
            style={{
              padding: '8px 16px',
              background: 'var(--primary-color)',
              color: 'white',
              border: 'none',
              borderRadius: '4px',
              cursor: loading ? 'not-allowed' : 'pointer',
              opacity: loading ? 0.6 : 1,
              fontSize: '13px',
              whiteSpace: 'nowrap'
            }}
          >
            {loading ? '⏳ 로딩 중...' : '🔄 수동 새로고침'}
          </button>
        </div>
      </div>

      {error && (
        <div style={{
          padding: '12px',
          background: 'var(--warning-bg)',
          border: '1px solid var(--warning-border)',
          borderRadius: '8px',
          color: 'var(--warning-text)'
        }}>
          {error}
        </div>
      )}

      {/* Logs Display */}
      <div style={{
        background: '#1e1e1e',
        borderRadius: '8px',
        padding: '16px',
        maxHeight: '600px',
        overflowY: 'auto',
        fontFamily: 'monospace',
        fontSize: '13px'
      }}>
        {logs.length === 0 ? (
          <div style={{ color: '#888', textAlign: 'center', padding: '32px' }}>
            로그가 없습니다
          </div>
        ) : (
          logs.map((log, idx) => (
            <div
              key={idx}
              style={{
                padding: '8px',
                borderBottom: idx < logs.length - 1 ? '1px solid #333' : 'none',
                lineHeight: '1.5'
              }}
            >
              <div style={{ display: 'flex', gap: '12px', alignItems: 'flex-start' }}>
                <span style={{ color: '#888', minWidth: '180px', flexShrink: 0 }}>
                  {log.timestamp}
                </span>
                <span
                  style={{
                    color: getLevelColor(log.level),
                    fontWeight: '600',
                    minWidth: '80px',
                    flexShrink: 0
                  }}
                >
                  {log.level}
                </span>
                <span style={{ color: '#aaa', minWidth: '200px', flexShrink: 0 }}>
                  {log.module}
                </span>
                <span style={{ color: '#ddd', flex: 1, wordBreak: 'break-word' }}>
                  {log.message}
                </span>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Log count */}
      <div style={{ 
        fontSize: '12px', 
        color: 'var(--text-gray)', 
        textAlign: 'center'
      }}>
        표시 중: {logs.length}개 로그
      </div>
    </div>
  )
}
