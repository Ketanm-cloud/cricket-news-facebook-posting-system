// Show times in the phone's own time zone.
document.querySelectorAll("time[data-ts]").forEach(t => {
  t.textContent = new Date(t.dataset.ts * 1000).toLocaleString([], {dateStyle: "medium", timeStyle: "short"});
});
document.querySelectorAll(".at").forEach(input => input.addEventListener("input", () => {
  input.form.when_ts.value = input.value ? Math.floor(new Date(input.value) / 1000) : "";
}));
// Shrink big phone photos before upload. This also removes their location data.
document.querySelectorAll("input[type=file]").forEach(input => input.addEventListener("change", async () => {
  const file = input.files[0];
  if (!file) return;
  const buttons = input.form.querySelectorAll("button");
  buttons.forEach(b => b.disabled = true);
  try {
    const image = await createImageBitmap(file);
    const scale = Math.min(1, 2048 / Math.max(image.width, image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise(done => canvas.toBlob(done, "image/jpeg", 0.9));
    const files = new DataTransfer();
    files.items.add(new File([blob], "photo.jpg", {type: "image/jpeg"}));
    input.files = files.files;
  } catch {
    input.value = "";
    alert("That photo can't be opened. Try a JPG or PNG.");
  } finally {
    buttons.forEach(b => b.disabled = false);
  }
}));
