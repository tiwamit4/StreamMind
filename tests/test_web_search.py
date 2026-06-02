from StreamMind.core.web_search import build_web_context, parse_serper_results


def test_parse_serper_results_uses_organic_sources():
    sources = parse_serper_results(
        {
            "organic": [
                {
                    "title": "Jalahalli, Karnataka, India Weather Forecast | AccuWeather",
                    "link": "https://www.accuweather.com/en/in/jalahalli/2870717/weather-forecast/2870717",
                    "snippet": "10-Day Weather Forecast ; Today. 5/28. 87° 69°.",
                    "position": 1,
                }
            ]
        }
    )

    assert len(sources) == 1
    assert sources[0].title == "Jalahalli, Karnataka, India Weather Forecast | AccuWeather"
    assert sources[0].url == "https://www.accuweather.com/en/in/jalahalli/2870717/weather-forecast/2870717"
    assert "87°" in sources[0].snippet


def test_build_web_context_includes_sources():
    sources = parse_serper_results(
        {
            "organic": [
                {
                    "title": "Current Weather, Jalahalli",
                    "link": "https://www.weatherunion.com/now/bengaluru/000122/jalahalli/003159/",
                    "snippet": "Today's maximum temperature in Jalahalli is 33.9°C.",
                }
            ]
        }
    )

    context = build_web_context("temperature of jalahalli west, bangalore", sources)

    assert "temperature of jalahalli west, bangalore" in context
    assert "Current Weather, Jalahalli" in context
    assert "33.9°C" in context
