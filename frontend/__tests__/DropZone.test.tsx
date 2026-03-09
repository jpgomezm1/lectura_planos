import { render, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import DropZone from "@/components/upload/DropZone";

describe("DropZone", () => {
  it("shows upload instructions", () => {
    render(<DropZone onFileSelected={jest.fn()} />);
    expect(screen.getByText("Click to upload")).toBeInTheDocument();
    expect(screen.getByText(/drag and drop/i)).toBeInTheDocument();
  });

  it("accepts PDF files", async () => {
    const onFile = jest.fn();
    const user = userEvent.setup();
    render(<DropZone onFileSelected={onFile} />);

    const file = new File(["%PDF-1.4"], "plan.pdf", { type: "application/pdf" });
    const input = screen.getByTestId("file-input");
    await user.upload(input, file);

    expect(onFile).toHaveBeenCalledWith(file);
    expect(screen.getByText("plan.pdf")).toBeInTheDocument();
  });

  it("rejects non-PDF files via drag and drop", () => {
    const onFile = jest.fn();
    render(<DropZone onFileSelected={onFile} />);

    const file = new File(["img"], "photo.png", { type: "image/png" });
    const label = screen.getByText("Click to upload").closest("label")!;

    fireEvent.drop(label, {
      dataTransfer: { files: [file] },
    });

    expect(onFile).not.toHaveBeenCalled();
    expect(screen.getByText("Only PDF files are accepted.")).toBeInTheDocument();
  });

  it("displays filename after selection", async () => {
    const onFile = jest.fn();
    const user = userEvent.setup();
    render(<DropZone onFileSelected={onFile} />);

    const file = new File(["%PDF-1.4"], "structural_plans.pdf", { type: "application/pdf" });
    const input = screen.getByTestId("file-input");
    await user.upload(input, file);

    expect(screen.getByText("structural_plans.pdf")).toBeInTheDocument();
    expect(screen.queryByText("Click to upload")).not.toBeInTheDocument();
  });
});
