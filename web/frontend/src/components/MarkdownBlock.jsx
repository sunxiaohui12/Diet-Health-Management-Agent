import ReactMarkdown from 'react-markdown'

export default function MarkdownBlock({ children, emptyText = '暂无内容' }) {
  const content = String(children || '').trim()
  if (!content) {
    return <p className="empty">{emptyText}</p>
  }

  return (
    <div className="markdownBody">
      <ReactMarkdown>{content}</ReactMarkdown>
    </div>
  )
}
