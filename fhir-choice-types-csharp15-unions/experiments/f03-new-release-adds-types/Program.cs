// Q: FHIR R5 added Attachment and Reference to Observation.value[x]. What happens to code written against the
// R4 list when the union gains those two cases? Expected: this does not compile.
using Fhir.Choice;

ObservationValueR5 value = new Attachment { ContentType = "image/png", Url = "http://example.org/x.png" };
Console.WriteLine(WrittenForR4.Describe(value));

public sealed class Attachment
{
    public string? ContentType { get; set; }
    public string? Url { get; set; }
}

public union ObservationValueR5(
    Quantity, CodeableConcept, string, bool, int, Range, Ratio, SampledData, FhirTime, FhirDateTime, Period,
    Attachment, Reference);

public static class WrittenForR4
{
    public static string Describe(ObservationValueR5 value) => value switch
    {
        Quantity q => $"{q.Value} {q.Unit}",
        CodeableConcept c => c.Text ?? "(coded)",
        string s => s,
        bool b => b ? "true" : "false",
        int n => n.ToString(),
        Range r => $"{r.Low?.Value} to {r.High?.Value}",
        Ratio r => $"{r.Numerator?.Value} : {r.Denominator?.Value}",
        SampledData => "sampled data",
        FhirTime t => t.Text,
        FhirDateTime d => d.Text,
        Period p => $"{p.Start} to {p.End}",
        null => "(no value)",
    };
}
