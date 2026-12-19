/* File bytes stay outside the account DOM. Inspection never publishes. */
window.MargenUpload = (() => {
  const MiB = 1024 * 1024;
  const size = bytes => bytes < MiB ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / MiB).toFixed(1)} MB`;
  // Archivo y original viajan en base64 dentro de un JSON: MAX_BODY de portal/app.py.
  const MAX_BODY = 22 * MiB, FIELDS = 64 * 1024, encodedSize = bytes => Math.ceil(bytes / 3) * 4;
  const tooLarge = (file, original) => encodedSize(file.size) + encodedSize(original?.size || 0) + FIELDS > MAX_BODY
    ? `${original ? 'El archivo y el original juntos ocupan' : 'El archivo ocupa'} ${size(file.size + (original?.size || 0))} y un envío admite hasta ${size(Math.floor((MAX_BODY - FIELDS) / 4) * 3)}. ${original ? 'Quita el original adjunto o sube un archivo más liviano.' : 'Sube un archivo más liviano.'}`
    : '';
  function create({api, navigate = url => location.assign(url)}) {
    const dialog = document.querySelector('#upload-dialog'), form = dialog.querySelector('form');
    const input = form.elements.file, drop = form.querySelector('[data-upload-drop]');
    const report = form.querySelector('[data-upload-report]'), status = form.querySelector('[data-upload-status]');
    const error = form.querySelector('.form-error'), submit = form.querySelector('[type=submit]');
    let selected = null, inspection = null, encoded = null, revision = null, generation = 0, busy = false, autoTitle = ''; 
    // Starting style (docs/estilos.md): only where Margen owns the design. Own HTML stays as it is.
    const gallery = form.querySelector('[data-upload-estilos]'), galleryNote = form.querySelector('[data-upload-estilo-nota]');
    const styleInputs = [...form.querySelectorAll('input[name=estilo]')], PREF = 'margen-estilo-preferido';
    const styleName = value => styleInputs.find(i => i.value === value)?.closest('label').querySelector('strong').textContent || value;
    const preferred = () => { try { const v = localStorage.getItem(PREF); return styleInputs.some(i => i.value === v) && v !== 'propio' ? v : 'producto'; } catch { return 'producto'; } };
    const NOTES = {
      margen: current => `Documento de Margen con el estilo «${styleName(current)}». Elige otro para cambiar su aspecto; el contenido no cambia.`,
      pdf: () => 'Margen arma la vista por páginas del PDF con este estilo. El original no cambia.',
      'margen-anterior': () => 'Este documento es anterior a los estilos y conserva su aspecto editorial. Para cambiarlo, vuelve a generarlo con un estilo.',
      propio: () => 'Tu HTML trae su propio diseño y se conserva tal cual. Margen solo añade la barra, los comentarios y compartir.'
    };
    function offer(info) {
      gallery.hidden = !info;
      if (!info) return;
      const choice = info.applicable ? (info.reason === 'margen' ? info.current : preferred()) : 'propio';
      for (const input of styleInputs) { input.disabled = info.applicable ? input.value === 'propio' : input.value !== 'propio'; input.checked = input.value === choice; }
      galleryNote.textContent = (NOTES[info.reason] || NOTES.propio)(info.current);
    }

    const node = (tag, text, cls) => { const el = document.createElement(tag); el.textContent = text; if(cls) el.className = cls; return el; };
    const base64 = file => new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(',')[1]);
      reader.onerror = () => reject(Error('No se pudo leer el archivo. Vuelve a seleccionarlo.'));
      reader.readAsDataURL(file);
    });
    function state(message, working = false) {
      status.textContent = message;
      form.setAttribute('aria-busy', String(working));
      submit.disabled = working || !inspection;
      submit.textContent = working && busy ? 'Guardando…' : revision ? 'Guardar borrador' : 'Crear artefacto privado';
    }
    async function choose(files) {
      if (busy) return;
      const ticket = ++generation;
      selected = null; inspection = null; encoded = null; report.hidden = true; error.textContent = ''; offer(null);
      state('');
      if (!files?.length) return;
      if (files.length !== 1) { error.textContent = 'Selecciona un archivo. Para incluir imágenes y estilos, agrúpalos en un ZIP.'; return; }
      const file = files[0], extension = file.name.split('.').pop().toLowerCase();
      if (!['html', 'htm', 'pdf', 'zip'].includes(extension)) { error.textContent = 'Elige un HTML, un PDF o un ZIP con tu página y sus recursos.'; return; }
      if (!file.size || file.size > (extension === 'pdf' ? 12 : 15) * MiB) { error.textContent = extension === 'pdf' ? 'El PDF debe ocupar entre 1 byte y 12 MB.' : 'El HTML o ZIP debe ocupar entre 1 byte y 15 MB.'; return; }
      selected = file;
      state(`Revisando ${file.name} · ${size(file.size)}…`, true);
      try {
        const data = await base64(file);
        if (ticket !== generation) return;
        const result = await api('/api/uploads/inspect', {method: 'POST', body: JSON.stringify({name: file.name, data})});
        if (ticket !== generation) return;
        inspection = result; encoded = data;
        if (!form.elements.title.value.trim() || form.elements.title.value === autoTitle) { autoTitle = result.title || file.name.replace(/\.[^.]+$/, ''); form.elements.title.value = autoTitle; }
        form.elements.original.disabled = result.kind === 'pdf';
        if (result.kind === 'pdf') form.elements.original.value = ''; 
        report.replaceChildren();
        const heading = node('div', '', 'upload-file-heading');
        heading.append(node('strong', file.name), node('span', `${result.kind.toUpperCase()} · ${size(file.size)}`, 'upload-file-meta'));
        report.append(heading);
        const details = [];
        if (result.entry) details.push(`Página inicial: ${result.entry}`);
        if (result.pages) details.push(`${result.pages} páginas · vista previa visual`);
        details.push(result.estilo?.reason === 'margen' ? 'Documento generado con Margen.' : result.kind === 'html' ? 'Tu diseño se conserva. Puedes subir HTML sin usar la biblioteca.' : result.kind === 'zip' ? 'Página estática con sus recursos locales.' : 'Se conserva el original para descargarlo.');
        report.append(node('p', details.join(' ')));
        if (result.files?.length > 1) {
          const list = node('details', ''); list.append(node('summary', `${result.files.length} archivos revisados`));
          const ul = node('ul', '', 'upload-file-list');
          for (const f of result.files) { const li = node('li', ''); li.append(node('span', f.path), node('small', size(f.size))); ul.append(li); }
          list.append(ul); report.append(list);
        }
        if (result.warnings?.length) {
          const box = node('div', '', 'upload-warnings'); box.append(node('strong', 'Antes de continuar'));
          const ul = node('ul', ''); result.warnings.forEach(warning => ul.append(node('li', warning))); box.append(ul); report.append(box);
        }
        report.hidden = false; offer(result.estilo);
        state('Archivo revisado. Aún no se ha creado ningún artefacto.');
      } catch (e) { if (ticket === generation) { inspection = null; error.textContent = e.message; state('No se pudo preparar el archivo.'); } }
    }
    input.addEventListener('change', () => choose(input.files));
    form.elements.original.addEventListener('change', () => { if (selected && !busy) error.textContent = tooLarge(selected, form.elements.original.files[0]); });
    drop.addEventListener('dragover', e => { e.preventDefault(); if (!busy) drop.dataset.dragging = ''; });
    drop.addEventListener('dragleave', e => { if (!drop.contains(e.relatedTarget)) delete drop.dataset.dragging; });
    drop.addEventListener('drop', e => { e.preventDefault(); delete drop.dataset.dragging; choose(e.dataTransfer.files); });
    form.addEventListener('submit', async e => {
      e.preventDefault();
      if (busy || !inspection || !selected || !encoded || !form.reportValidity()) return;
      busy = true; error.textContent = ''; state(revision ? 'Guardando la revisión como borrador…' : 'Guardando tu artefacto privado…', true);
      for (const el of form.querySelectorAll('[data-close],input,select')) el.disabled = true;
      try {
        const body = {name:selected.name, data:encoded, title:form.elements.title.value, space:form.elements.space.value,
          ...(revision ? {artifact:revision.id, expected_current:revision.current_version, mode:'draft'} : {}),
          source:{agent:form.elements.agent.value, device:form.elements.device.value, session:form.elements.session.value}};
        if (inspection.entry) body.entry = inspection.entry;
        const estilo = styleInputs.find(i => i.checked)?.value;
        if (inspection.estilo?.applicable && estilo && estilo !== 'propio') { body.estilo = estilo; try { localStorage.setItem(PREF, estilo); } catch {} }
        const original = form.elements.original.files[0];
        if (original) {
          if (original.size > 12 * MiB) throw Error('El original debe ocupar menos de 12 MB.');
          if (tooLarge(selected, original)) throw Error(tooLarge(selected, original));
          body.attachments = [{name:'original.' + original.name.split('.').pop().toLowerCase(), data:await base64(original)}];
        }
        const json = JSON.stringify(body);
        if (new TextEncoder().encode(json).length > MAX_BODY) throw Error(tooLarge(selected, original) || `El envío supera ${size(MAX_BODY)}. Quita el original adjunto o acorta el título y la procedencia.`);
        const result = await api('/api/uploads', {method:'POST', body:json});
        navigate('/a/' + encodeURIComponent(result.id) + (result.state === 'draft' ? '?version=' + encodeURIComponent(result.version) : ''));
      } catch (e) { error.textContent = e.message; }
      finally { busy = false; for (const el of form.querySelectorAll('[data-close],input,select')) el.disabled = false; form.elements.original.disabled = inspection?.kind === 'pdf'; offer(inspection?.estilo); state(inspection ? 'Archivo preparado para guardar.' : ''); }
    });
    dialog.addEventListener('cancel', e => { if (busy) e.preventDefault(); });
    dialog.addEventListener('close', () => { ++generation; selected = inspection = encoded = null; });
    return {open(artifact = null, files = null) {
      if (busy) return;
      ++generation; revision = artifact ? {id:artifact.id, current_version:artifact.current_version} : null;
      selected = inspection = encoded = null; autoTitle = ''; form.reset(); form.elements.original.disabled = false; error.textContent = ''; report.hidden = true; offer(null);
      form.elements.title.value = artifact?.title || ''; form.elements.space.value = artifact?.space || 'Personal';
      form.querySelector('#upload-heading').textContent = artifact ? 'Subir una revisión' : 'Un archivo. Un enlace.';
      form.querySelector('[data-upload-intro]').textContent = artifact ? 'Revisa una nueva versión antes de cambiar lo que ven tus lectores. El enlace y los comentarios se conservan.' : 'Arrastra tu documento y compártelo cuando esté listo. Empieza privado, con tu diseño y tu contenido.';
      state(''); dialog.showModal();
      if (files?.length) choose(files);
    }};
  }
  return {create};
})();
