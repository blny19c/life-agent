// 卡片渲染器注册表：前端按 card.type 分发，新卡片 = 加一个渲染器 + 注册一行
import type { Card } from '../../api/types'
import WeatherCard from './WeatherCard'
import OutfitCard from './OutfitCard'
import RecipeCard from './RecipeCard'
import RestaurantCard from './RestaurantCard'
import ItineraryCard from './ItineraryCard'
import MallCard from './MallCard'
import AttractionCard from './AttractionCard'

const RENDERERS: Record<string, (c: Card) => JSX.Element | null> = {
  weather: (c) => <WeatherCard card={c} />,
  outfit: (c) => <OutfitCard card={c} />,
  recipe: (c) => <RecipeCard card={c} />,
  restaurant: (c) => <RestaurantCard card={c} />,
  itinerary: (c) => <ItineraryCard card={c} />,
  mall: (c) => <MallCard card={c} />,
  attraction: (c) => <AttractionCard card={c} />,
}

export default function CardBlock({ card }: { card: Card }) {
  const render = RENDERERS[card.type]
  if (!render) {
    return (
      <div className="my-2 rounded-xl border border-dashed border-gray-300 bg-white p-4 text-sm text-gray-500">
        暂不支持的卡片类型：{card.type}
      </div>
    )
  }
  return <>{render(card)}</>
}
