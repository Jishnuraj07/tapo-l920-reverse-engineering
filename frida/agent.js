const Java = require('frida-java-bridge').default;

Java.perform(function () {
  try {
    var Gson = Java.use('com.google.gson.Gson');
    Gson.toJson.overload('java.lang.Object').implementation = function (o) {
      var r = this.toJson(o);
      try {
        if (r) {
          var isShadow = r.indexOf('reported') !== -1 || r.indexOf('desired') !== -1;
          var isEffect = r.indexOf('lighting_effect') !== -1 ||
                         r.indexOf('display_colors') !== -1 ||
                         r.indexOf('expansion_strategy') !== -1;
          var isSolid = !isShadow && r.length < 300 &&
                        r.indexOf('brightness') !== -1 &&
                        (r.indexOf('color_temp') !== -1 ||
                         (r.indexOf('hue') !== -1 && r.indexOf('saturation') !== -1));
          if (isEffect || isSolid) {
            send({ tag: 'CAP', kind: isEffect ? 'effect' : 'solid', len: r.length, json: r });
          }
        }
      } catch (e) {}
      return r;
    };
    send({ tag: 'READY', msg: 'gson toJson(Object) hooked (effect+solid)' });
  } catch (e) {
    send({ tag: 'ERR', e: String(e) });
  }
});
