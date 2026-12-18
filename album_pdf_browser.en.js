// Picalmo: printing and direct PDF download work independently and offline.
(() => {
  const gallery = document.querySelector('.gallery');
  const saveNotes = document.querySelector('#save-notes');
  if (!gallery || !saveNotes) return;
  const status = document.querySelector('#note-status');
  const title = () => (document.querySelector('#title h1')?.textContent.trim()
                    || document.querySelector('header h1')?.textContent.trim()
                    || document.title.trim() || 'Album');
  const entries = () => Array.from(gallery.querySelectorAll('.card'), card => ({
    img: card.querySelector('.thumb img'),
    note: card.querySelector('textarea')?.value || ''
  })).filter(item => item.img);

  function frameSize(property,fallback) {
    const value = parseFloat(getComputedStyle(gallery).getPropertyValue(property));
    return value >= 80 && value <= 600 ? value : fallback;
  }

  function photoData(img, photos) {
    const file = img.getAttribute('src').split('/').pop();
    const number = /^(\d+)\.png$/i.exec(file);
    return number && photos[Number(number[1])-1];
  }

  const button = (id,label,after) => {
    // Older notes.js may have registered a combined print handler on the old node.
    document.getElementById(id)?.remove();
    const b = document.createElement('button');
    b.type = 'button';
    b.id = id;
    b.textContent = label;
    after.after(' ',b);
    return b;
  };
  const print = button('print-album','Print album',saveNotes);
  const pdf = button('save-pdf','Save as PDF',print);
  const style = document.createElement('style');
  style.textContent = `
    #album-print-view { display: none; }
    @media print {
      @page { size: auto; margin: 12mm; }
      body.psm-print { background: white; color: black; }
      body.psm-print > :not(#album-print-view) { display: none !important; }
      body.psm-print > #album-print-view { display: block !important; padding: 0; margin: 0; max-width: none; }
      #album-print-view h1 { text-align: center; font-size: 18pt; }
      #album-print-view .print-grid { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: flex-start; gap: 3.4mm; }
      #album-print-view figure { flex: 0 0 min(100%,var(--card-w)); min-width: 0; margin: 0; text-align: center; break-inside: avoid; }
      #album-print-view img { display: block; width: 100%; height: var(--card-h); object-fit: scale-down; margin: auto; }
      #album-print-view figcaption { white-space: pre-wrap; overflow-wrap: anywhere; }
    }`;
  document.getElementById('psm-print-rules')?.remove();
  {
    style.id = 'psm-print-rules';
    document.head.append(style);
  }
  print.onclick = async () => {
    const section = document.createElement('main');
    section.id = 'album-print-view';
    const heading = document.createElement('h1');
    heading.textContent = title();
    section.append(heading);
    const grid = document.createElement('div');
    grid.className = 'print-grid';
    grid.style.setProperty('--card-w',(frameSize('--width',240)*.9)+'px');
    grid.style.setProperty('--card-h',(frameSize('--height',180)*.9)+'px');
    section.append(grid);
    print.disabled = true;
    const cleanup = () => {
      document.body.classList.remove('psm-print');
      section.remove();
      print.disabled = false;
      window.removeEventListener('afterprint',cleanup);
    };
    try {
      const photos = await loadPhotos().catch(() => []);
      const images = [];
      const cover = document.getElementById('album-cover');
      if (cover) {
        const poster = new Image();
        poster.src = cover.src;
        poster.style.cssText = 'display:block;margin:auto;max-width:100%;max-height:94vh;break-after:page';
        section.prepend(poster);
        images.push(poster);
      }
      for (const {img,note} of entries()) {
        const figure = document.createElement('figure');
        const picture = new Image();
        picture.src = photoData(img,photos) || img.currentSrc || img.src;
        images.push(picture);
        figure.append(picture);
        if (note) {
          const caption = document.createElement('figcaption');
          caption.textContent = note;
          figure.append(caption);
        }
        grid.append(figure);
      }
      document.body.append(section);
      await Promise.all(images.map(img => img.decode()));
      document.body.classList.add('psm-print');
      window.addEventListener('afterprint',cleanup);
      window.print();
    } catch {
      cleanup();
      status.textContent = 'Could not read the photo. Check the thumbs folder.';
    }
  };

  // A4 pages rendered to JPEG. Byte offsets, including binary streams, are
  // measured by Blob.size. No external font or library is needed to open the PDF.
  function pdfFile(pages,w,h) {
    const parts = [];
    const offsets = [0];
    let size = 0;
    const add = value => {
      const blob = value instanceof Blob ? value : new Blob([value]);
      parts.push(blob);
      size += blob.size;
    };
    const obj = (n,body) => {
      offsets[n] = size;
      add(n+' 0 obj\n');
      for (const part of body) add(part);
      add('\nendobj\n');
    };
    add('%PDF-1.4\n');
    obj(1,['<< /Type /Catalog /Pages 2 0 R >>']);
    const refs = pages.map((_,i)=>(3+i*3)+' 0 R').join(' ');
    obj(2,['<< /Type /Pages /Count '+pages.length+' /Kids ['+refs+'] >>']);
    pages.forEach((pic,i) => {
      const n = 3+i*3;
      obj(n,[`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << /XObject << /P ${n+1} 0 R >> >> /Contents ${n+2} 0 R >>`]);
      obj(n+1,[`<< /Type /XObject /Subtype /Image /Width ${w} /Height ${h} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${pic.size} >>\nstream\n`,pic,'\nendstream']);
      const paint = 'q 595.28 0 0 841.89 0 0 cm /P Do Q\n';
      obj(n+2,[`<< /Length ${paint.length} >>\nstream\n`,paint,'endstream']);
    });
    const xref = size;
    add(`xref\n0 ${offsets.length}\n0000000000 65535 f \n`);
    offsets.slice(1).forEach(offset => add(String(offset).padStart(10,'0')+' 00000 n \n'));
    add(`trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
    return new Blob(parts,{type:'application/pdf'});
  }

  function loadPhotos() {
    if (Array.isArray(window.albumPdfImages)) return Promise.resolve(window.albumPdfImages);
    return new Promise((resolve,reject) => {
      const script = document.createElement('script');
      script.src = 'pdf-images.js';
      script.onload = () => {script.remove(); resolve(window.albumPdfImages);};
      script.onerror = () => {script.remove(); reject(Error('Place pdf-images.js in the album folder.'));};
      document.head.append(script);
    });
  }
  pdf.onclick = async () => {
    pdf.disabled = true;
    const cards = entries();
    const name = title();
    try {
      const photos = await loadPhotos();
      const canvas = document.createElement('canvas');
      const W = canvas.width = 1240, H = canvas.height = 1754, margin = 70;
      const c = canvas.getContext('2d');
      const pages = [];
      let y;
      const reset = () => {
        c.fillStyle = 'white';
        c.fillRect(0,0,W,H);
        c.fillStyle = '#222';
        c.textAlign = 'center';
        c.font = '26px sans-serif';
        y = margin;
      };
      const flush = async () => {
        const jpeg = await new Promise(resolve => canvas.toBlob(resolve,'image/jpeg',.9));
        if (!jpeg) throw Error('Could not create PDF page.');
        pages.push(jpeg);
        reset();
      };
      reset();
      const cover = document.getElementById('album-cover');
      if (cover) {
        await cover.decode();
        c.drawImage(cover,0,0,W,H);
        await flush();
      }
      c.font = 'bold 38px sans-serif';
      c.fillText(name,W/2,y+36,W-2*margin);
      c.font = '26px sans-serif';
      y += 80;
      const scale = 150/96*.9;
      const boxW = Math.round(frameSize('--width',240)*scale);
      const boxH = Math.round(frameSize('--height',180)*scale);
      const gap = 20, lineH = 26;
      const columns = Math.max(1,Math.floor((W-2*margin+gap)/(boxW+gap)));
      const left = (W-columns*boxW-(columns-1)*gap)/2;
      const wrap = note => {
        if (!note) return [];
        const lines = [];
        for (const paragraph of note.replace(/\r\n?/g,'\n').split('\n')) {
          let line = '';
          for (const ch of paragraph) {
            if (line && c.measureText(line+ch).width>boxW) {
              lines.push(line);
              line = '';
            }
            line += ch;
          }
          lines.push(line);
        }
        return lines;
      };
      for (let i=0;i<cards.length;i+=columns) {
        const row = cards.slice(i,i+columns);
        status.textContent = `Creating PDF: ${Math.min(i+columns,cards.length)} / ${cards.length}`;
        c.font = '21px sans-serif';
        const notes = row.map(card=>wrap(card.note));
        const count = Math.max(...notes.map(lines=>lines.length));
        const needed = boxH+(count ? 6+count*lineH : 0);
        // Move a complete row where possible. Very long captions continue
        // in their own columns on the following page.
        if (y + Math.min(needed,H-2*margin) > H-margin && (i>0 || y+boxH+lineH>H-margin)) await flush();
        for (const [col,{img}] of row.entries()) {
          const url = photoData(img,photos);
          if (!url) throw Error('The photos do not match the PDF image data.');
          const photo = new Image();
          photo.src = url;
          await photo.decode();
          const ratio = Math.min(1,boxW/photo.width,boxH/photo.height);
          const w = photo.width*ratio, h = photo.height*ratio;
          c.drawImage(photo,left+col*(boxW+gap)+(boxW-w)/2,y+(boxH-h)/2,w,h);
        }
        y += boxH + (count ? 6 : 0);
        for (let line=0;line<count;line++) {
          if (y+lineH > H-margin) await flush();
          c.font = '21px sans-serif';
          notes.forEach((lines,col)=>{
            if (line<lines.length) c.fillText(lines[line],left+col*(boxW+gap)+boxW/2,y+21);
          });
          y += lineH;
        }
        y += gap;
      }
      await flush();
      const url = URL.createObjectURL(pdfFile(pages,W,H));
      const link = document.createElement('a');
      link.href=url;
      link.download=name.replace(/[<>:"/\\|?*]/g,'_')+'.pdf';
      link.click();
      setTimeout(()=>URL.revokeObjectURL(url),60000);
      status.textContent='PDF created.';
    } catch (error) {
      status.textContent='Save PDF: '+error.message;
    } finally {
      pdf.disabled=false;
    }
  };
})();
