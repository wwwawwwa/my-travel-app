from textwrap import dedent
from agno.agent import Agent
from agno.run.agent import RunOutput
from agno.tools.tavily import TavilyTools
import streamlit as st
import re
from agno.models.openai import OpenAILike
from icalendar import Calendar, Event
from datetime import datetime, timedelta


def generate_ics_content(plan_text:str, start_date: datetime = None) -> bytes:
    cal = Calendar()
    cal.add('prodid','-//AI Travel Planner//github.com//')
    cal.add('version', '2.0')

    if start_date is None:
        start_date = datetime.today()

    day_pattern = re.compile(r'Day (\d+)[:\s]+(.*?)(?=Day \d+|$)', re.DOTALL)
    days = day_pattern.findall(plan_text)

    if not days:
        event = Event()
        event.add('summary', "Travel Itinerary")
        event.add('description', plan_text)
        event.add('dtstart', start_date.date())
        event.add('dtend', start_date.date())
        event.add("dtstamp", datetime.now())
        cal.add_component(event)
    else:
        for day_num, day_content in days:
            day_num = int(day_num)
            current_date = start_date + timedelta(days=day_num - 1)
            event = Event()
            event.add('summary', f"Day {day_num} Itinerary")
            event.add('description', day_content.strip())
            event.add('dtstart', current_date.date())
            event.add('dtend', current_date.date())
            event.add("dtstamp", datetime.now())
            cal.add_component(event)

    return cal.to_ical()

# Streamlit UI
st.title("AI Travel Planner ✈️")
st.caption("使用智谱 GLM + Tavily 搜索，自动生成旅行行程")

if 'itinerary' not in st.session_state:
    st.session_state.itinerary = None

# 输入 API
zhipu_api_key = st.text_input("输入 智谱 API Key", type="password")
tavily_api_key = st.text_input("输入 Tavily API Key", type="password")

if zhipu_api_key and tavily_api_key:
    zhipu_base_url = "https://open.bigmodel.cn/api/paas/v4"
    zhipu_model_id = "glm-4-plus"

    # 研究员（正确工具名：tavily_search）
    researcher = Agent(
        name="Researcher",
        role="专门搜索穷游攻略、平价住宿、青年旅舍、低价美食、免费景点、交通省钱方案",
        model=OpenAILike(
            id=zhipu_model_id,
            api_key=zhipu_api_key,
            base_url=zhipu_base_url,
        ),
        description=dedent("""
        你是专业穷游搜索员，只查找高性价比、低成本旅行资源：
        青年旅舍、平价民宿、便宜连锁酒店、免费公园、免费打卡点、地道平价小吃、
        公交/地铁省钱交通方式，必须带上详细地址。
        """),
        instructions=[
            "使用 tavily_search 搜索【穷游、平价、低成本】相关内容。",
            "重点收集：青旅/平价酒店名称+详细地址、免费景点、低价门票景点、平价小吃街、实惠餐馆地址。",
            "避开高端酒店、网红高价餐厅、收费昂贵景点。",
            "所有地点必须保留真实详细地址，方便直接导航。",
        ],
        tools=[TavilyTools(api_key=tavily_api_key)],
        add_datetime_to_context=True,
    )

    # 规划师
    planner = Agent(
        name="Planner",
        role="制作省钱穷游每日行程，主打性价比、低成本、实惠出行",
        model=OpenAILike(
            id=zhipu_model_id,
            api_key=zhipu_api_key,
            base_url=zhipu_base_url,
        ),
        description=dedent("""
        你是资深穷游规划师，专门为预算有限的人设计省钱旅行方案，
        全程以「便宜、实惠、性价比高」为核心，拒绝高消费。
        """),
        instructions=[
            "严格按照 Day 1 / Day 2 分天排版。",
            "每天必须写明：【平价住宿/青旅 + 完整详细地址】",
            "优先安排：免费景点、开放式街区、免费公园、低收费景区。",
            "美食只推荐本地小吃、平价饭馆、美食街，标注具体地址。",
            "交通优先公交、地铁、步行，给出省钱出行建议。",
            "禁止推荐豪华酒店、高端餐厅、昂贵娱乐项目。",
            "所有景点、住宿、餐饮全部写清楚详细地址，方便导航。",
        ],
        add_datetime_to_context=True,
    )

    destination = st.text_input("你想去哪里？")
    num_days = st.number_input("旅行几天？", min_value=1, max_value=30, value=3)

    col1, col2 = st.columns(2)
    with col1:
        if st.button("生成行程"):
            with st.spinner("正在搜索平价住宿、免费景点、穷游美食..."):
                research = researcher.run(f"{destination}{num_days}天穷游攻略，青年旅舍、平价住宿、免费景点、平价小吃、交通省钱方案、详细地址", stream=False)

            with st.spinner("正在制作低成本穷游行程..."):
                prompt = f"""
                目的地：{destination}
                天数：{num_days} 天
                搜索资料：{research.content}

                强制穷游要求：
                1. 全程穷游、低成本、高性价比，控制旅行开销
                2. 每日推荐：青年旅舍/平价民宿/实惠连锁酒店 + 完整详细地址
                3. 优先安排免费景点、免费打卡地、低价景区
                4. 餐饮只推荐本地平价小吃、美食街、实惠小店，附带地址
                5. 交通以公交、地铁、步行为主，给出省钱建议
                6. 严格按 Day1~Day{num_days} 分段，结构清晰
                """
                response = planner.run(prompt, stream=False)
                st.session_state.itinerary = response.content
                st.markdown(response.content)

    with col2:
        if st.session_state.itinerary:
            ics = generate_ics_content(st.session_state.itinerary)
            st.download_button(
                label="下载行程日历（.ics）",
                data=ics,
                file_name="travel_itinerary.ics",
                mime="text/calendar"
            )