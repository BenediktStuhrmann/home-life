# Changelog

## 0.3.5

- Add a versioned query string to web assets so Home Assistant ingress cannot reuse an old UI bundle.

## 0.3.4

- Start the web UI only after the document is ready, avoiding ingress timing errors.

## 0.3.3

- Serve ingress-aware asset URLs from the Home Life HTML entry point.

## 0.3.2

- Fix static asset loading when the web UI is opened through a Home Assistant ingress URL without a trailing slash.

## 0.3.1

- Fix API URL resolution when the web UI is opened through a Home Assistant ingress path.

## 0.3.0

- Over MQTT, every task and every goal that is not archived is now a switch in Home
  Assistant: off is open, on is completed. Each can be ticked off or reopened there.

## 0.2.0

- Optional MQTT connection: Home Assistant discovers sensors for tasks and goals and a
  button that completes the next task. Off by default; turn it on in the configuration.

## 0.1.0

- First version: tasks and goals (Ziele) with deadlines, planned dates and progress.
