# Service Portal Widgets — Canonical Code Blocks

Reusable answer bank for Service Portal / AngularJS guide pages. Every block carries the
parameter comments the user requires (what it is / when / why), so it can be pasted into a
new guide page without re-deriving the explanation.

## Lifecycle

1. **Server Script** — server. Runs first. Queries GlideRecord, builds the `data` object.
2. **HTML Template** — browser. Renders second against that initial data.
3. **Client Controller** (client script tab) — browser. Runs third. User interaction, `$scope` updates.
4. **Link Function** — browser. Optional, after compile/link, direct DOM manipulation.

## Widget anatomy

| Part | Widget Editor tab | Runs where |
|---|---|---|
| HTML template | `template` | Client (browser) |
| Client controller | `client script` | Client (browser) |
| Server script | `server script` | Server (ServiceNow) |
| Link function | `link` | Client (browser), after render |

## Widget server script — named function (what `server.get` calls)

The client's `server.get('getIncidents', ...)` resolves to a function of that exact name here.
Return value becomes `response.data`. Rename on one side only and the call silently returns nothing.

```javascript
// Server script — runs server-side on ServiceNow
// Declares getIncidents() — the client reaches it via server.get('getIncidents', ...).
// The name MUST match the string the client passes, character for character.
function getIncidents() {
  var gr = new GlideRecord('incident');
  gr.addQuery('active', 'true');
  gr.setLimit(10);
  gr.query();
  var rows = [];
  while (gr.next()) {
    rows.push({ number: gr.number, short_description: gr.short_description });
  }
  return rows;   // becomes response.data on the client
}
```

## Widget server script — routed method (alternative pattern)

Use when a widget already wraps everything in `process(request, response)`; branch on a method
name instead of declaring one function per call.

```javascript
// Server script — routed method variant
// 'request'  — data sent FROM the client (params, body, headers).
// 'response' — the object used to send data BACK. setBody() = JSON, setStatus(200) = success.
(function process(/*RESTAPIRequest*/ request, /*RESTAPIResponse*/ response) {
  var gr = new GlideRecord('incident');
  gr.addQuery('active', 'true');
  gr.setLimit(10);
  gr.query();
  var data = [];
  while (gr.next()) {
    data.push({ number: gr.number, short_description: gr.short_description });
  }
  response.setBody({ data: data });
})(request, response);
```

> Pair each client `server.get(...)` with the server form that actually answers it. Named-function client call + anonymous `process()` server block on the same page is an inconsistency the user will catch.

## Client controller — `$scope` / `server` / `c`

```javascript
// Client controller (AngularJS) — runs client-side in the browser
// 'c' is shorthand for 'this' — the controller object the HTML template calls
// as c.refresh(). Anything hung on 'c' is reachable from the template.
function($scope, server) {
  // $scope — the data model shared between this controller and the template.
  //          Use it for values AngularJS must watch and auto-repaint in the UI.
  // server — ServiceNow's bridge to THIS widget's own server script.
  //          Use it when only this widget needs the data; no cross-widget reuse.
  var c = this;
  c.refresh = function() {
    server.get('getIncidents', {}, function(response) {
      $scope.widget.incidents = response.data;
    });
  };
  c.refresh();  // run once on load
}
```

## Scripted REST API + `$http`

API side:

```javascript
// Scripted REST API — runs server-side. Endpoint: /api/x_company/incidents
(function process(request, response) {
  var gr = new GlideRecord('incident');
  gr.addQuery('active', 'true');
  gr.setLimit(request.queryParams?.limit || 10);
  gr.query();
  var data = [];
  while (gr.next()) {
    data.push({ number: gr.number, short_description: gr.short_description });
  }
  response.setBody({ success: true, data: data });
  response.setStatus(200);
})(request, response);
```

Widget side:

```javascript
// Client controller — runs client-side
// $http   — the browser's messenger: give it a URL, it fetches and hands back JSON.
// options — admin-set widget/instance options (api_endpoint). Read from the record,
//           never hardcode the URL: it changes dev -> test -> prod.
// $scope.$apply — required after an async $http response so AngularJS repaints.
function($scope, $http, options) {
  var c = this;
  c.incidents = [];
  c.loading = true;
  c.error = null;

  $http.get(options.api_endpoint || '/api/x_company/incidents')
    .then(function (res) {
      $scope.$apply(function () {
        c.incidents = res.data.data;
        c.loading = false;
      });
    })
    .catch(function (err) {
      $scope.$apply(function () {
        c.error = 'Could not load data. Status: ' + (err.status || 'unknown');
        c.loading = false;
      });
    });
}
```

## GlideAjax — client-callable Script Include

Script Include (check **Client callable**, extend `AbstractAjaxProcessor`):

```javascript
var x_company_incident_utils = Class.create();
x_company_incident_utils.prototype = Object.extendsObject(AbstractAjaxProcessor, {
  getActiveIncidentCount: function () {
    var gr = new GlideRecord('incident');
    gr.addQuery('active', 'true');
    gr.query();
    return gr.getRowCount();
  },
  getIncidentByNumber: function () {
    var number = this.getParameter('sysparm_number');
    var gr = new GlideRecord('incident');
    gr.addQuery('number', number);
    gr.query();
    return gr.next() ? gr.getValue('short_description') : 'Not found';
  },
  type: 'x_company_incident_utils'
});
```

Client controller:

```javascript
// Client controller — runs client-side
// new GlideAjax('name')            — courier addressed to the Script Include
// addParam('sysparm_name', 'method') — which server method to run (required)
// addParam('sysparm_x', value)      — extra input the server reads via getParameter()
// getXML(callback)                  — async send; callback fires with the XML reply
// response.documentElement.getAttribute('answer') — the return value as a string
function($scope) {
  var c = this;
  c.incidentCount = 0;

  var ga = new GlideAjax('x_company_incident_utils');
  ga.addParam('sysparm_name', 'getActiveIncidentCount');
  ga.getXML(function (response) {
    var answer = response.documentElement.getAttribute('answer');
    $scope.$apply(function () { c.incidentCount = answer; });
  });
}
```

## Decision table

| Approach | Reusable across widgets | External data (JDBC) | Response format | Best for |
|---|---|---|---|---|
| Widget server script + `server.get` | No | No | JSON | One simple widget |
| Scripted REST API + `$http` | Yes (widgets, mobile, external) | Yes | JSON | Shared/async/custom headers |
| GlideAjax + client-callable Script Include | Yes | Yes | XML | Shared server logic, no REST endpoint |

## Setup options checklist

Widget record, HTML template, client script, server script, widget options, client script
dependencies, CSS, choice list, ACL, and **widget instance** (`sp_instance`) — the placement
record created when a widget is dragged onto a page. Each instance gets its own controller and
`$scope` copy; instance options override widget-level options.

## Different-view-per-user

| Stack | Mechanism |
|---|---|
| UI Builder / Next Experience | Page Variants + Audience + Order |
| Classic Service Portal | Page Route Maps (`sp_page_route_map`), User Criteria (`Can View` / `Cannot View`), Widget Instances with different options |
