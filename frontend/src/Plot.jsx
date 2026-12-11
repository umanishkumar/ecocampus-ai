import Plotly from 'plotly.js-basic-dist-min'
import createPlotlyComponent from 'react-plotly.js/factory'

const factory = createPlotlyComponent.default ?? createPlotlyComponent
const Plot = factory(Plotly.default ?? Plotly)

export default function Chart({ data, layout = {}, height = 340 }) {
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
        font: { color: '#171917', size: 12, family: 'Inter, system-ui, Segoe UI, sans-serif' },
        xaxis: { gridcolor: '#e6e8e2', zerolinecolor: '#d9ddd5', ...xaxis },
        yaxis: { gridcolor: '#e6e8e2', zerolinecolor: '#d9ddd5', ...yaxis },
        ...rest,
      }}
      config={{ displaylogo: false, responsive: true }}
      useResizeHandler
      style={{ width: '100%' }}
    />
  )
}
