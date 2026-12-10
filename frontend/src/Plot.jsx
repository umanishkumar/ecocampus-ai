import Plotly from 'plotly.js-basic-dist-min'
import createPlotlyComponent from 'react-plotly.js/factory'

const factory = createPlotlyComponent.default ?? createPlotlyComponent
const Plot = factory(Plotly.default ?? Plotly)

export default function Chart({ data, layout = {}, height = 340 }) {
  return (
    <Plot
      data={data}
      layout={{
        autosize: true,
        height,
        margin: { l: 55, r: 20, t: 20, b: 45 },
        legend: { orientation: 'h', y: 1.15 },
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        ...layout,
      }}
      config={{ displaylogo: false, responsive: true }}
      useResizeHandler
      style={{ width: '100%' }}
    />
  )
}
