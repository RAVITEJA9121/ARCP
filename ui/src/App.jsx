import { useState, useEffect, useRef } from 'react'
import { Send, Settings, BarChart2, Trash2, Cpu, Zap, Activity } from 'lucide-react'
import { chat, getAnalytics, invalidateCache } from './api'
import './index.css'

function App() {
  // Context State
  const [config, setConfig] = useState({
    user_id: 'test-user',
    tenant_id: 'tenant-1',
    department: 'engineering',
    project_id: ''
  })
  
  // Chat State
  const [prompt, setPrompt] = useState('')
  const [messages, setMessages] = useState([])
  const [isTyping, setIsTyping] = useState(false)
  const messagesEndRef = useRef(null)

  // Analytics State
  const [analytics, setAnalytics] = useState(null)
  
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  const fetchAnalytics = async () => {
    try {
      const data = await getAnalytics()
      setAnalytics(data)
    } catch (err) {
      console.error(err)
    }
  }

  useEffect(() => {
    fetchAnalytics()
    // Poll analytics every 5s
    const interval = setInterval(fetchAnalytics, 5000)
    return () => clearInterval(interval)
  }, [])

  const handleSend = async (e) => {
    e.preventDefault()
    if (!prompt.trim()) return

    const userMessage = { role: 'user', content: prompt }
    setMessages(prev => [...prev, userMessage])
    setPrompt('')
    setIsTyping(true)

    try {
      const requestPayload = {
        ...config,
        prompt: userMessage.content
      }
      
      const response = await chat(requestPayload)
      
      const aiMessage = {
        role: 'assistant',
        content: response.answer,
        meta: {
          source: response.source,
          similarity: response.similarity,
          cache_entry_id: response.cache_entry_id,
          request_id: response.request_id
        }
      }
      setMessages(prev => [...prev, aiMessage])
      fetchAnalytics() // Update analytics right after response
    } catch (err) {
      const errorMessage = {
        role: 'error',
        content: err.message || 'An error occurred connecting to the platform.'
      }
      setMessages(prev => [...prev, errorMessage])
    } finally {
      setIsTyping(false)
    }
  }

  const handleInvalidate = async () => {
    try {
      const res = await invalidateCache({
        tenant_id: config.tenant_id || undefined,
        department: config.department || undefined
      })
      alert(`Successfully invalidated ${res.invalidated_count} cache entries!`)
      fetchAnalytics()
    } catch (err) {
      alert(`Error invalidating cache: ${err.message}`)
    }
  }

  return (
    <div className="app-container">
      {/* Sidebar / Configuration */}
      <aside className="sidebar">
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '1rem' }}>
          <div style={{ padding: '0.5rem', background: 'var(--bg-accent)', borderRadius: 'var(--radius-md)', color: 'white' }}>
            <Zap size={24} />
          </div>
          <div>
            <h2 style={{ marginBottom: 0, fontSize: '1.25rem' }}>ArcPlatform</h2>
            <div className="text-xs text-muted">Test Environment</div>
          </div>
        </div>

        <div className="card">
          <h3 style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '1rem' }}>
            <Settings size={18} /> Context
          </h3>
          <div className="input-group">
            <label className="input-label">User ID</label>
            <input 
              className="input-field" 
              value={config.user_id} 
              onChange={e => setConfig({...config, user_id: e.target.value})}
            />
          </div>
          <div className="input-group">
            <label className="input-label">Tenant ID</label>
            <input 
              className="input-field" 
              value={config.tenant_id} 
              onChange={e => setConfig({...config, tenant_id: e.target.value})}
            />
          </div>
          <div className="input-group">
            <label className="input-label">Department</label>
            <input 
              className="input-field" 
              value={config.department} 
              onChange={e => setConfig({...config, department: e.target.value})}
            />
          </div>
        </div>

        <div className="card">
          <h3 style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '1rem' }}>
            <BarChart2 size={18} /> Analytics
          </h3>
          {analytics ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', marginTop: '1rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span className="text-muted text-sm">Total Requests</span>
                <span style={{ fontWeight: 600 }}>{analytics.request_count}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span className="text-muted text-sm">Cache Hits</span>
                <span style={{ fontWeight: 600, color: 'var(--color-cache)' }}>{analytics.cache_hit_count}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span className="text-muted text-sm">Hit Rate</span>
                <span style={{ fontWeight: 600 }}>{(analytics.cache_hit_rate * 100).toFixed(1)}%</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span className="text-muted text-sm">Tokens Saved</span>
                <span style={{ fontWeight: 600, color: 'var(--color-cache)' }}>{analytics.tokens_saved_estimate}</span>
              </div>
            </div>
          ) : (
            <div className="text-sm text-muted">Loading analytics...</div>
          )}
        </div>

        <div className="card" style={{ marginTop: 'auto' }}>
          <h3 style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '1rem', color: '#ef4444' }}>
            <Trash2 size={18} /> Cache Management
          </h3>
          <p className="text-xs text-muted" style={{ marginBottom: '1rem' }}>
            Invalidate cache entries for current tenant/department.
          </p>
          <button className="btn btn-danger" style={{ width: '100%' }} onClick={handleInvalidate}>
            Invalidate Context Cache
          </button>
        </div>
      </aside>

      {/* Main Chat Area */}
      <main className="main-content">
        <div style={{ flex: 1, overflowY: 'auto', padding: '2rem', display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
          {messages.length === 0 ? (
            <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', opacity: 0.5 }}>
              <Activity size={48} style={{ marginBottom: '1rem' }} />
              <h2>Send a prompt to begin</h2>
              <p>The first request will hit the LLM. Identical subsequent requests will hit the cache.</p>
            </div>
          ) : (
            messages.map((msg, i) => (
              <div key={i} className={`animate-fade-in ${msg.role === 'user' ? 'message-user' : 'message-assistant'}`} style={{
                alignSelf: msg.role === 'user' ? 'flex-end' : 'flex-start',
                maxWidth: '80%',
              }}>
                <div style={{
                  background: msg.role === 'user' ? 'var(--bg-accent)' : 'var(--bg-surface)',
                  color: msg.role === 'user' ? 'white' : 'var(--text-primary)',
                  padding: '1rem',
                  borderRadius: 'var(--radius-lg)',
                  borderBottomRightRadius: msg.role === 'user' ? 0 : 'var(--radius-lg)',
                  borderBottomLeftRadius: msg.role === 'assistant' ? 0 : 'var(--radius-lg)',
                  boxShadow: 'var(--shadow-sm)',
                  border: msg.role === 'assistant' ? '1px solid var(--border-subtle)' : 'none',
                }}>
                  {msg.role === 'error' ? (
                    <div style={{ color: '#ef4444' }}>{msg.content}</div>
                  ) : (
                    <div style={{ whiteSpace: 'pre-wrap' }}>{msg.content}</div>
                  )}
                </div>
                
                {/* Metadata Banner for AI responses */}
                {msg.role === 'assistant' && msg.meta && (
                  <div style={{ display: 'flex', gap: '0.75rem', marginTop: '0.5rem', alignItems: 'center', paddingLeft: '0.5rem' }}>
                    <span className={`badge ${msg.meta.source === 'cache' ? 'badge-cache' : 'badge-llm'}`}>
                      <Cpu size={12} style={{ marginRight: '0.25rem' }} />
                      {msg.meta.source.toUpperCase()}
                    </span>
                    {msg.meta.similarity && (
                      <span className="text-xs text-muted">
                        Sim: {(msg.meta.similarity * 100).toFixed(1)}%
                      </span>
                    )}
                    <span className="text-xs text-muted" style={{ display: 'flex', alignItems: 'center', gap: '0.25rem' }}>
                       ID: {msg.meta.request_id.slice(0, 8)}...
                    </span>
                  </div>
                )}
              </div>
            ))
          )}
          
          {isTyping && (
             <div className="animate-fade-in" style={{ alignSelf: 'flex-start', background: 'var(--bg-surface)', padding: '1rem', borderRadius: 'var(--radius-lg)', border: '1px solid var(--border-subtle)' }}>
               <div className="text-muted" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                 <Cpu size={16} className="animate-pulse" /> Processing...
               </div>
             </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Input Area */}
        <div style={{ padding: '1.5rem', background: 'var(--bg-base)', borderTop: '1px solid var(--border-subtle)' }}>
          <form onSubmit={handleSend} style={{ display: 'flex', gap: '1rem', maxWidth: '800px', margin: '0 auto' }}>
            <input
              type="text"
              className="input-field"
              style={{ flex: 1, padding: '1rem', fontSize: '1rem' }}
              placeholder="Ask the AI (try repeating a question)..."
              value={prompt}
              onChange={e => setPrompt(e.target.value)}
              disabled={isTyping}
            />
            <button type="submit" className="btn btn-primary" disabled={isTyping || !prompt.trim()}>
              <Send size={20} />
              <span style={{ display: 'none' }}>Send</span>
            </button>
          </form>
        </div>
      </main>
    </div>
  )
}

export default App
