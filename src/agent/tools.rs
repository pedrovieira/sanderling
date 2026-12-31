//! What an agent can ask for, as it is told.

use serde::Deserialize;
use serde_json::{Value, json};

#[derive(Debug, Deserialize)]
#[serde(rename_all = "snake_case", tag = "tool", content = "arguments")]
pub enum Call {
    Open(Open),
    Read(Read),
    Click(Click),
    Fill(Fill),
    Press(Press),
    Scroll(Scroll),
    Go(Go),
    Tabs(Tabs),
    Wait(Wait),
    Screenshot(Screenshot),
    Evaluate(Evaluate),
    Steps(Steps),
}

/// Something on a page: the number behind it, or the name it has there.
#[derive(Clone, Debug, PartialEq)]
pub enum Target {
    Number(u64),
    Name(String),
}

impl<'de> Deserialize<'de> for Target {
    fn deserialize<D: serde::Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        let value = Value::deserialize(deserializer)?;
        if let Some(number) = value.as_u64() {
            return Ok(Self::Number(number));
        }
        let text = value.as_str().map(str::trim).filter(|text| !text.is_empty());
        let text = text.ok_or_else(|| {
            serde::de::Error::custom("an element is its number on the page, such as 12, or its name")
        })?;
        // Models often send numbers as text.
        Ok(text.parse().map_or_else(|_| Self::Name(text.to_owned()), Self::Number))
    }
}

/// Several calls in one. Each has the name of the tool in `do`, and its arguments beside it.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Steps {
    pub steps: Vec<Value>,
}

/// The tools that can be a step.
const STEPS: [&str; 8] = ["open", "click", "fill", "press", "scroll", "go", "wait", "read"];

impl Steps {
    /// Understands all of them, so that nothing is done if one is wrong.
    pub fn parse(self) -> Result<Vec<(String, Call)>, String> {
        if self.steps.is_empty() {
            return Err("There are no steps.".into());
        }
        let steps = self.steps.into_iter().enumerate();
        steps.map(|(index, step)| parse_step(step).map_err(|error| format!("Step {}: {error}", index + 1))).collect()
    }
}

fn parse_step(step: Value) -> Result<(String, Call), String> {
    let Value::Object(mut arguments) = step else {
        return Err("A step is an object, such as {\"do\": \"click\", \"element\": \"Sign in\"}.".into());
    };
    let name = match arguments.remove("do") {
        Some(Value::String(name)) if STEPS.contains(&name.as_str()) => name,
        _ => return Err(format!("`do` has to be one of: {}.", STEPS.join(", "))),
    };
    if name == "fill" && !arguments.contains_key("fields") {
        let mut field = serde_json::Map::new();
        for key in ["element", "value"] {
            field.extend(arguments.remove_entry(key));
        }
        arguments.insert("fields".into(), json!([field]));
    }
    let call = Call::parse(&name, Value::Object(arguments))?;
    Ok((name, call))
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Open {
    pub url: String,
    #[serde(default)]
    pub new_tab: bool,
}

#[derive(Debug, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Read {
    pub part: Option<usize>,
    pub find: Option<String>,
    pub links: bool,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Click {
    pub element: Target,
    #[serde(default)]
    pub how: How,
    pub dialog: Option<String>,
}

#[derive(Clone, Copy, Debug, Default, Deserialize, PartialEq)]
#[serde(rename_all = "snake_case")]
pub enum How {
    #[default]
    Click,
    Double,
    Right,
    Hover,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Fill {
    pub fields: Vec<Field>,
    #[serde(default)]
    pub submit: bool,
    pub dialog: Option<String>,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Field {
    pub element: Target,
    pub value: Value,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Press {
    pub key: String,
    pub dialog: Option<String>,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Scroll {
    pub to: To,
    pub element: Option<Target>,
}

#[derive(Clone, Copy, Debug, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum To {
    Down,
    Up,
    Top,
    Bottom,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Go {
    pub to: Direction,
}

#[derive(Clone, Copy, Debug, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Direction {
    Back,
    Forward,
    Reload,
}

#[derive(Debug, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Tabs {
    pub switch_to: Option<usize>,
    pub close: Option<usize>,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Wait {
    pub text: Option<String>,
    #[serde(default)]
    pub gone: bool,
    pub seconds: Option<f64>,
}

#[derive(Debug, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Screenshot {}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Evaluate {
    pub script: String,
}

impl Call {
    pub fn parse(name: &str, arguments: Value) -> Result<Self, String> {
        let arguments = if arguments.is_null() { json!({}) } else { arguments };
        serde_json::from_value(json!({ "tool": name, "arguments": arguments }))
            .map_err(|error| format!("These arguments do not fit: {error}"))
    }
}

pub fn has(name: &str) -> bool {
    list().iter().any(|tool| tool["name"] == name)
}

/// Kept short, because an agent has all of it in mind all the time.
pub fn list() -> Vec<Value> {
    let element = json!({ "type": ["integer", "string"], "description": "Its number on the page, or its name there" });
    let dialog = json!({
        "type": "string",
        "description": "Answer if the page asks \"are you sure?\" and the like: \"accept\", or the text it asks for. Without it, the answer is cancel."
    });
    let tool = |name: &str, title: &str, description: &str, is_reading: bool, properties: Value, required: &[&str]| {
        json!({
            "name": name,
            "description": description,
            "inputSchema": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": false,
            },
            "annotations": { "title": title, "readOnlyHint": is_reading, "openWorldHint": true },
        })
    };
    vec![
        tool(
            "open",
            "Open a page",
            "Open a web address and get the page's text.",
            true,
            json!({
                "url": { "type": "string" },
                "new_tab": { "type": "boolean", "description": "Keep the current page open" },
            }),
            &["url"],
        ),
        tool(
            "read",
            "Read the page",
            "Get the text of the current page, or only the lines with some words.",
            true,
            json!({
                "part": { "type": "integer", "description": "Which part of a long page, from 1" },
                "find": { "type": "string", "description": "Only lines with this text, and those next to them" },
                "links": { "type": "boolean", "description": "Also show where links lead" },
            }),
            &[],
        ),
        tool(
            "click",
            "Click",
            "Click an element, and get what is new on the page.",
            false,
            json!({
                "element": element,
                "how": { "type": "string", "enum": ["click", "double", "right", "hover"] },
                "dialog": dialog,
            }),
            &["element"],
        ),
        tool(
            "fill",
            "Fill in a form",
            "Fill in one or more fields, replacing what they hold: text, the name of a choice, true or false for a checkbox, or a date such as 2026-12-31.",
            false,
            json!({
                "fields": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": { "element": element, "value": { "type": ["string", "boolean", "number"] } },
                        "required": ["element", "value"],
                    },
                },
                "submit": { "type": "boolean", "description": "Press Enter in the last field afterwards" },
                "dialog": dialog,
            }),
            &["fields"],
        ),
        tool(
            "steps",
            "Do several things",
            "Do several things one after the other, and get the page at the end. Much faster than one call for each. Each step waits for the page and for its element. Stops at the first that fails. For what you would do anyway, whatever the pages in between say.",
            false,
            json!({
                "steps": {
                    "type": "array",
                    "description": "Such as [{\"do\":\"open\",\"url\":\"example.com\"},{\"do\":\"fill\",\"element\":\"Search\",\"value\":\"shoes\",\"submit\":true},{\"do\":\"click\",\"element\":\"Red shoes\"}]. The arguments are those of the tool with that name.",
                    "items": {
                        "type": "object",
                        "properties": { "do": { "type": "string", "enum": STEPS } },
                        "required": ["do"],
                    },
                },
            }),
            &["steps"],
        ),
        tool(
            "press",
            "Press a key",
            "Press a key where the focus is, such as Enter, Escape, Tab, ArrowDown or Control+A.",
            false,
            json!({ "key": { "type": "string" }, "dialog": dialog }),
            &["key"],
        ),
        tool(
            "scroll",
            "Scroll",
            "Scroll the page, or the list that an element is in, to load more of it. Not needed only to read.",
            true,
            json!({
                "to": { "type": "string", "enum": ["down", "up", "top", "bottom"] },
                "element": element,
            }),
            &["to"],
        ),
        tool(
            "go",
            "Go back, forward or reload",
            "Go back or forward in the tab's history, or reload the page.",
            true,
            json!({ "to": { "type": "string", "enum": ["back", "forward", "reload"] } }),
            &["to"],
        ),
        tool(
            "tabs",
            "Tabs",
            "List the open tabs, and first switch to one or close one if asked.",
            true,
            json!({ "switch_to": { "type": "integer" }, "close": { "type": "integer" } }),
            &[],
        ),
        tool(
            "wait",
            "Wait",
            "Wait until some text is on the page, or is gone, or only for a time.",
            true,
            json!({
                "text": { "type": "string" },
                "gone": { "type": "boolean" },
                "seconds": { "type": "number", "description": "At most this long, up to 60. 10 if left out" },
            }),
            &[],
        ),
        tool(
            "screenshot",
            "Take a picture",
            "Get a picture of the visible part of the page. For how things look; use `read` for what they say.",
            true,
            json!({}),
            &[],
        ),
        tool(
            "evaluate",
            "Run JavaScript",
            "Run JavaScript in the page and get the value of the last expression. Promises are not waited for.",
            false,
            json!({ "script": { "type": "string" } }),
            &["script"],
        ),
    ]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_tool_is_understood() {
        for tool in list() {
            let name = tool["name"].as_str().unwrap();
            // The arguments that it says it needs, with something in each.
            let arguments: serde_json::Map<_, _> = tool["inputSchema"]["required"]
                .as_array()
                .unwrap()
                .iter()
                .map(|key| {
                    let key = key.as_str().unwrap();
                    let property = &tool["inputSchema"]["properties"][key];
                    let value = match property["type"].as_str().unwrap_or("integer") {
                        "integer" => json!(1),
                        "array" => json!([{ "element": "2", "value": true }]),
                        _ => property["enum"].get(0).cloned().unwrap_or(json!("text")),
                    };
                    (key.to_owned(), value)
                })
                .collect();
            Call::parse(name, arguments.into()).unwrap_or_else(|error| panic!("{name}: {error}"));
        }
    }

    #[test]
    fn mistakes_are_explained() {
        let error = Call::parse("click", json!({ "element": true })).unwrap_err();
        assert!(error.contains("such as 12"), "{error}");
        let error = Call::parse("open", json!({})).unwrap_err();
        assert!(error.contains("url"), "{error}");
    }

    #[test]
    fn steps() {
        let parse = |steps| match Call::parse("steps", json!({ "steps": steps })) {
            Ok(Call::Steps(steps)) => steps.parse(),
            other => panic!("{other:?}"),
        };
        let steps = parse(json!([
            { "do": "fill", "element": "Email", "value": "a@b.c", "submit": true },
            { "do": "click", "element": " 12 " },
        ]));
        let steps = steps.unwrap();
        assert!(matches!(&steps[0].1, Call::Fill(fill) if fill.submit && fill.fields[0].element == Target::Name("Email".into())));
        assert!(matches!(&steps[1].1, Call::Click(click) if click.element == Target::Number(12)));
        for wrong in [
            json!([]),
            json!(["click"]),
            json!([{ "element": 1 }]),
            json!([{ "do": "evaluate", "script": "1" }]),
            json!([{ "do": "steps", "steps": [] }]),
            json!([{ "do": "click", "element": 1 }, { "do": "click", "elment": 2 }]),
            json!([{ "do": "click", "element": "" }]),
        ] {
            assert!(parse(wrong.clone()).is_err(), "{wrong}");
        }
    }
}
