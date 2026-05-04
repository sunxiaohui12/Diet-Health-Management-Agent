import MarkdownBlock from './MarkdownBlock.jsx'

const mealLabels = {
  breakfast: '早餐',
  lunch: '午餐',
  dinner: '晚餐',
  snack: '加餐',
}

function MacroStrip({ plan }) {
  if (!plan) return null
  return (
    <div className="macroStrip">
      <div>
        <span>推荐热量</span>
        <strong>{plan.calorie_target_recommended} kcal</strong>
      </div>
      <div>
        <span>方案总热量</span>
        <strong>{plan.daily_total_calories} kcal</strong>
      </div>
      <div>
        <span>蛋白质</span>
        <strong>{plan.daily_total_protein_g} g</strong>
      </div>
      <div>
        <span>碳水</span>
        <strong>{plan.daily_total_carbs_g} g</strong>
      </div>
      <div>
        <span>脂肪</span>
        <strong>{plan.daily_total_fat_g} g</strong>
      </div>
    </div>
  )
}

export default function DietPlanPanel({ result }) {
  const plan = result?.diet_plan
  const meals = plan?.meals || {}

  return (
    <section className="grid two">
      <div className="card">
        <div className="sectionTitle">
          <h2>饮食建议模块</h2>
          <p>来自 LangGraph 主流程中的结构化饮食规划。</p>
        </div>
        {plan ? (
          <>
            <MacroStrip plan={plan} />
            <div className="mealCards">
              {Object.entries(meals).map(([mealType, meal]) => (
                <article className="mealCard" key={mealType}>
                  <div className="mealHead">
                    <h3>{mealLabels[mealType] || mealType}</h3>
                    <span>{meal.total_calories} kcal</span>
                  </div>
                  <ul>
                    {(meal.selected_foods || []).map((food) => (
                      <li key={`${mealType}-${food.name}`}>
                        <strong>{food.name}</strong>
                        <span>
                          {food.calories} kcal · P {food.protein_g}g · C {food.carbs_g}g · F {food.fat_g}g
                        </span>
                      </li>
                    ))}
                  </ul>
                </article>
              ))}
            </div>
            {plan.notes?.length > 0 && (
              <div className="notes">
                {plan.notes.map((note) => (
                  <span key={note}>{note}</span>
                ))}
              </div>
            )}
          </>
        ) : (
          <p className="empty">请先在“健康评估”页生成一次结果。</p>
        )}
      </div>

      <section className="card report">
        <div className="sectionTitle">
          <h2>饮食报告</h2>
          <p>由真实 LLM 基于饮食规划生成。</p>
        </div>
        <MarkdownBlock emptyText="暂无饮食报告">{result?.diet_report}</MarkdownBlock>
      </section>
    </section>
  )
}
