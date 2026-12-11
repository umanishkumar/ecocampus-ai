import Plotly from 'plotly.js-basic-dist-min'
import createPlotlyComponent from 'react-plotly.js/factory'

const factory = createPlotlyComponent.default ?? createPlotlyComponent
const Plot = factory(Plotly.default ?? Plotly)

export default function Chart({ data, layout = {}, height = 340 }) {
  const dark = typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches
  const ink = dark ? '#e5e7eb' : '#0f172a'
  const grid = dark ? '#243049' : '#e2e8f0'
  const { xaxis = {}, yaxis = {}, ...rest } = layout

  return (
    <Plot
      data={data}
      layout={{
        autosize: true,
        height,
        margin: { l: 55, r: 20, t: 24, b: 45 },
        legend: { orientation: 'h', y: 1.15 },
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { color: ink, size: 12 },
        xaxis: { gridcolor: grid, zerolinecolor: grid, ...xaxis },
        yaxis: { gridcolor: grid, zerolinecolor: grid, ...yaxis },
        ...rest,
      }}
      config={{ displaylogo: false, responsive: true }}
      useResizeHandler
      style={{ width: '100%' }}
    />
  )
}
