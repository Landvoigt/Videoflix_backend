/*
 * Shows upload progress (0–100 %) when a film or episode form is saved with a new file.
 * The form is sent with XMLHttpRequest instead of a normal submit, so the browser
 * reports how many bytes are uploaded. Afterwards the page continues as usual:
 * on success Django redirects (we follow), on validation errors its form page is shown.
 */
(function () {
  'use strict';

  function hasNewFile(form) {
    return Array.from(form.querySelectorAll('input[type="file"]')).some(function (input) {
      return input.files && input.files.length > 0;
    });
  }

  function megabytes(bytes) {
    return (bytes / 1024 / 1024).toFixed(1).replace(/\.0$/, '') + ' MB';
  }

  function buildPanel() {
    var panel = document.createElement('div');
    panel.className = 'upload-progress';
    panel.setAttribute('role', 'status');
    panel.innerHTML =
      '<div class="upload-progress__box">' +
      '<p class="upload-progress__title">Uploading video…</p>' +
      '<div class="upload-progress__track"><div class="upload-progress__bar"></div></div>' +
      '<p class="upload-progress__info"><span class="upload-progress__percent">0 %</span>' +
      '<span class="upload-progress__bytes"></span></p>' +
      '<p class="upload-progress__hint">Please keep this page open until the upload is finished.</p>' +
      '</div>';
    document.body.appendChild(panel);
    return {
      root: panel,
      title: panel.querySelector('.upload-progress__title'),
      bar: panel.querySelector('.upload-progress__bar'),
      percent: panel.querySelector('.upload-progress__percent'),
      bytes: panel.querySelector('.upload-progress__bytes'),
      hint: panel.querySelector('.upload-progress__hint'),
    };
  }

  function warnOnLeave(event) {
    event.preventDefault();
    event.returnValue = '';
  }

  function upload(form, submitter) {
    var data = new FormData(form);
    if (submitter && submitter.name) data.append(submitter.name, submitter.value);

    var buttons = form.querySelectorAll('input[type="submit"], button[type="submit"], button:not([type])');
    buttons.forEach(function (button) { button.disabled = true; });

    var panel = buildPanel();
    var action = new URL(form.getAttribute('action') || window.location.href, window.location.href).href;
    var xhr = new XMLHttpRequest();
    window.addEventListener('beforeunload', warnOnLeave);

    function finish() {
      window.removeEventListener('beforeunload', warnOnLeave);
    }

    function fail(message) {
      finish();
      panel.root.classList.add('upload-progress--error');
      panel.title.textContent = 'Upload failed';
      panel.hint.textContent = message;
      buttons.forEach(function (button) { button.disabled = false; });
      setTimeout(function () { panel.root.remove(); }, 6000);
    }

    xhr.upload.addEventListener('progress', function (event) {
      if (!event.lengthComputable) return;
      var percent = Math.floor((event.loaded / event.total) * 100);
      panel.bar.style.width = percent + '%';
      panel.percent.textContent = percent + ' %';
      panel.bytes.textContent = megabytes(event.loaded) + ' of ' + megabytes(event.total);
    });

    xhr.upload.addEventListener('load', function () {
      panel.bar.style.width = '100%';
      panel.percent.textContent = '100 %';
      panel.title.textContent = 'Upload complete – saving…';
      panel.root.classList.add('upload-progress--saving');
    });

    xhr.addEventListener('load', function () {
      finish();
      if (xhr.status >= 400) {
        fail('The server answered with error ' + xhr.status + '. Please try again.');
        return;
      }
      if (xhr.responseURL && xhr.responseURL !== action) {
        window.location.assign(xhr.responseURL); // saved: Django redirected
        return;
      }
      document.open(); // form with validation errors
      document.write(xhr.responseText);
      document.close();
    });

    xhr.addEventListener('error', function () {
      fail('The connection was lost. Please check your network and try again.');
    });

    xhr.open('POST', action);
    xhr.send(data);
  }

  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (!form.matches('#film_form, #episode_form') || !hasNewFile(form) || !window.FormData) return;
    event.preventDefault();
    upload(form, event.submitter);
  });
})();
