import React, { useState } from 'react'
import { apiFetch } from '../api'
import { useToast } from '../components/Toast'
import { LoadingButton } from '../components/LoadingButton'

export default function Upload(){
  const [name, setName] = useState('file_source')
  const [file, setFile] = useState<File|null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { showToast } = useToast()

  function downloadSampleCSV() {
    const csv = `table_name,column_name,data_type,nullable,description,table_description
products,product_id,INTEGER,false,상품 고유 ID,상품 정보를 저장하는 마스터 테이블
products,product_name,VARCHAR(200),false,상품명,상품 정보를 저장하는 마스터 테이블
products,price,DECIMAL(10-2),false,가격,상품 정보를 저장하는 마스터 테이블
products,category,VARCHAR(50),true,카테고리,상품 정보를 저장하는 마스터 테이블
products,stock_quantity,INTEGER,true,재고 수량,상품 정보를 저장하는 마스터 테이블
orders,order_id,INTEGER,false,주문 고유 ID,고객 주문 정보를 관리하는 트랜잭션 테이블
orders,product_id,INTEGER,false,상품 ID (FK),고객 주문 정보를 관리하는 트랜잭션 테이블
orders,order_date,DATE,false,주문 날짜,고객 주문 정보를 관리하는 트랜잭션 테이블
orders,quantity,INTEGER,false,주문 수량,고객 주문 정보를 관리하는 트랜잭션 테이블
orders,total_amount,DECIMAL(10-2),false,총 금액,고객 주문 정보를 관리하는 트랜잭션 테이블`
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'sample_schema.csv'
    a.click()
    URL.revokeObjectURL(url)
    showToast('CSV 샘플 파일이 다운로드되었습니다', 'success')
  }

  function downloadSampleExcel() {
    // Excel 샘플은 CSV와 동일한 데이터를 제공
    const csv = `table_name,column_name,data_type,nullable,description,table_description
products,product_id,INTEGER,false,상품 고유 ID,상품 정보를 저장하는 마스터 테이블
products,product_name,VARCHAR(200),false,상품명,상품 정보를 저장하는 마스터 테이블
products,price,DECIMAL(10-2),false,가격,상품 정보를 저장하는 마스터 테이블
products,category,VARCHAR(50),true,카테고리,상품 정보를 저장하는 마스터 테이블
products,stock_quantity,INTEGER,true,재고 수량,상품 정보를 저장하는 마스터 테이블
orders,order_id,INTEGER,false,주문 고유 ID,고객 주문 정보를 관리하는 트랜잭션 테이블
orders,product_id,INTEGER,false,상품 ID (FK),고객 주문 정보를 관리하는 트랜잭션 테이블
orders,order_date,DATE,false,주문 날짜,고객 주문 정보를 관리하는 트랜잭션 테이블
orders,quantity,INTEGER,false,주문 수량,고객 주문 정보를 관리하는 트랜잭션 테이블
orders,total_amount,DECIMAL(10-2),false,총 금액,고객 주문 정보를 관리하는 트랜잭션 테이블`
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'sample_schema.csv'
    a.click()
    URL.revokeObjectURL(url)
    showToast('Excel 샘플 파일이 다운로드되었습니다 (CSV 형식)', 'success')
  }

  function downloadSampleJSON() {
    const data = [
      { table_name: 'products', column_name: 'product_id', data_type: 'INTEGER', nullable: false, description: '상품 고유 ID', table_description: '상품 정보를 저장하는 마스터 테이블' },
      { table_name: 'products', column_name: 'product_name', data_type: 'VARCHAR(200)', nullable: false, description: '상품명', table_description: '상품 정보를 저장하는 마스터 테이블' },
      { table_name: 'products', column_name: 'price', data_type: 'DECIMAL(10,2)', nullable: false, description: '가격', table_description: '상품 정보를 저장하는 마스터 테이블' },
      { table_name: 'products', column_name: 'category', data_type: 'VARCHAR(50)', nullable: true, description: '카테고리', table_description: '상품 정보를 저장하는 마스터 테이블' },
      { table_name: 'products', column_name: 'stock_quantity', data_type: 'INTEGER', nullable: true, description: '재고 수량', table_description: '상품 정보를 저장하는 마스터 테이블' },
      { table_name: 'orders', column_name: 'order_id', data_type: 'INTEGER', nullable: false, description: '주문 고유 ID', table_description: '고객 주문 정보를 관리하는 트랜잭션 테이블' },
      { table_name: 'orders', column_name: 'product_id', data_type: 'INTEGER', nullable: false, description: '상품 ID (FK)', table_description: '고객 주문 정보를 관리하는 트랜잭션 테이블' },
      { table_name: 'orders', column_name: 'order_date', data_type: 'DATE', nullable: false, description: '주문 날짜', table_description: '고객 주문 정보를 관리하는 트랜잭션 테이블' },
      { table_name: 'orders', column_name: 'quantity', data_type: 'INTEGER', nullable: false, description: '주문 수량', table_description: '고객 주문 정보를 관리하는 트랜잭션 테이블' },
      { table_name: 'orders', column_name: 'total_amount', data_type: 'DECIMAL(10,2)', nullable: false, description: '총 금액', table_description: '고객 주문 정보를 관리하는 트랜잭션 테이블' }
    ]
    const json = JSON.stringify(data, null, 2)
    const blob = new Blob([json], { type: 'application/json;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'sample_schema.json'
    a.click()
    URL.revokeObjectURL(url)
    showToast('JSON 샘플 파일이 다운로드되었습니다', 'success')
  }

  function downloadSampleNDJSON() {
    const data = [
      { table_name: 'products', column_name: 'product_id', data_type: 'INTEGER', nullable: false, description: '상품 고유 ID', table_description: '상품 정보를 저장하는 마스터 테이블' },
      { table_name: 'products', column_name: 'product_name', data_type: 'VARCHAR(200)', nullable: false, description: '상품명', table_description: '상품 정보를 저장하는 마스터 테이블' },
      { table_name: 'products', column_name: 'price', data_type: 'DECIMAL(10,2)', nullable: false, description: '가격', table_description: '상품 정보를 저장하는 마스터 테이블' },
      { table_name: 'products', column_name: 'category', data_type: 'VARCHAR(50)', nullable: true, description: '카테고리', table_description: '상품 정보를 저장하는 마스터 테이블' },
      { table_name: 'products', column_name: 'stock_quantity', data_type: 'INTEGER', nullable: true, description: '재고 수량', table_description: '상품 정보를 저장하는 마스터 테이블' },
      { table_name: 'orders', column_name: 'order_id', data_type: 'INTEGER', nullable: false, description: '주문 고유 ID', table_description: '고객 주문 정보를 관리하는 트랜잭션 테이블' },
      { table_name: 'orders', column_name: 'product_id', data_type: 'INTEGER', nullable: false, description: '상품 ID (FK)', table_description: '고객 주문 정보를 관리하는 트랜잭션 테이블' },
      { table_name: 'orders', column_name: 'order_date', data_type: 'DATE', nullable: false, description: '주문 날짜', table_description: '고객 주문 정보를 관리하는 트랜잭션 테이블' },
      { table_name: 'orders', column_name: 'quantity', data_type: 'INTEGER', nullable: false, description: '주문 수량', table_description: '고객 주문 정보를 관리하는 트랜잭션 테이블' },
      { table_name: 'orders', column_name: 'total_amount', data_type: 'DECIMAL(10,2)', nullable: false, description: '총 금액', table_description: '고객 주문 정보를 관리하는 트랜잭션 테이블' }
    ]
    const ndjson = data.map(obj => JSON.stringify(obj)).join('\n')
    const blob = new Blob([ndjson], { type: 'application/x-ndjson;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'sample_schema.ndjson'
    a.click()
    URL.revokeObjectURL(url)
    showToast('NDJSON 샘플 파일이 다운로드되었습니다', 'success')
  }

  async function submit(){
    if(!file) {
      showToast('파일을 선택해주세요', 'warning')
      return
    }
    try {
      setLoading(true)
      setError('')
      const fd = new FormData()
      fd.append('source_name', name)
      fd.append('file', file)
      const r = await apiFetch(`/ingest/file`, { method:'POST', body: fd })
      if (!r.ok) {
        if (r.status === 401) {
          showToast('⚠️ API Key를 입력해주세요 (우측 상단)', 'warning')
        } else {
          const err = await r.json()
          showToast(err.detail || r.statusText, 'error')
        }
        return
      }
      const j = await r.json()
      showToast(`업로드/인덱싱 완료: ${j.source_id}, chunks: ${j.chunks_indexed}`, 'success')
      setFile(null)
    } catch (e: any) {
      showToast(e.message, 'error')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <h1>파일 업로드</h1>
      {error && <div className="warning-message">{error}</div>}

      <section className="section-card">
        <h3>샘플 파일 다운로드</h3>
        <p style={{color: 'var(--text-gray)', fontSize: '14px', marginBottom: '16px'}}>
          파일 형식별 샘플 파일을 다운로드하여 참고할 수 있습니다.
        </p>
        <div style={{display: 'flex', gap: '8px', flexWrap: 'wrap'}}>
          <button
            onClick={downloadSampleCSV}
            style={{
              padding: '10px 16px',
              background: 'var(--bg-card)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border-color)',
              borderRadius: '6px',
              cursor: 'pointer',
              fontSize: '14px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}
          >
            📄 CSV 샘플
          </button>
          <button
            onClick={downloadSampleExcel}
            style={{
              padding: '10px 16px',
              background: 'var(--bg-card)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border-color)',
              borderRadius: '6px',
              cursor: 'pointer',
              fontSize: '14px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}
          >
            📊 Excel 샘플
          </button>
          <button
            onClick={downloadSampleJSON}
            style={{
              padding: '10px 16px',
              background: 'var(--bg-card)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border-color)',
              borderRadius: '6px',
              cursor: 'pointer',
              fontSize: '14px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}
          >
            📋 JSON 샘플
          </button>
          <button
            onClick={downloadSampleNDJSON}
            style={{
              padding: '10px 16px',
              background: 'var(--bg-card)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border-color)',
              borderRadius: '6px',
              cursor: 'pointer',
              fontSize: '14px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}
          >
            📝 NDJSON 샘플
          </button>
        </div>
      </section>

      <section className="section-card">
        <h3>파일 업로드</h3>
        <div className="form-grid">
          <div className="form-group">
            <label>소스 이름</label>
            <input
              value={name}
              onChange={e=>setName(e.target.value)}
              placeholder="예: sales_data"
            />
          </div>

          <div className="form-group">
            <label>파일 선택</label>
            <input
              type="file"
              onChange={e=>setFile(e.target.files?.[0]||null)}
              accept=".csv,.xlsx,.xls,.json,.ndjson"
            />
            <div style={{fontSize:'12px', color:'var(--text-gray)', marginTop:'4px'}}>
              지원 형식: CSV, Excel (xlsx/xls), JSON, NDJSON
            </div>
          </div>

          <LoadingButton loading={loading} onClick={submit}>
            업로드 & 스키마 인덱싱
          </LoadingButton>
        </div>
      </section>
    </div>
  )
}
