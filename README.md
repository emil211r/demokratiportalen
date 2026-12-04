# demokratiportalen
# Demokratiportalen – kommunal overvågning

Dette repository indeholder en scraper, der henter dagsordenspunkter og AI-resuméer fra [Demokratiportalen](https://demokratiportalen.gravercentret.dk/) til journalistisk research på Nordjyskes Samfundsredaktion.

Formålet er at give redaktionen overblik over sager i de 11 nordjyske kommuner og et udgangspunkt for historier om politiske prioriteringer, myndighedsansvar og beslutningers konsekvenser.

## Sådan fungerer løsningen

1. GitHub Actions starter Python-scrapern.
2. Scrapern søger fra syv dage før til ti dage efter kørselsdatoen, inklusive begge datoer.
3. Resultatet gemmes i `demokratiportalen_agent_data.json`.
4. En separat planlagt ChatGPT-opgave kan læse filen fra GitHub og lave en journalistisk gennemgang ud fra redaktionens playbook.

GitHub Actions og ChatGPT-opgaven er to separate automatiseringer. At scrapern kører, betyder ikke i sig selv, at en ChatGPT-gennemgang er planlagt eller har adgang til resultatfilen.

## Tidsplan og manuel kørsel

Den tilsigtede opsætning er en GitHub-kørsel mandag kl. 07.00 dansk tid. Kontrollér den gældende tidsplan i `.github/workflows/demokratiportalen.yml` og under **Actions**. Det er konfigurationen i repositoryet, der er afgørende.

Sådan starter du en manuel kørsel på GitHub:

1. Åbn fanen **Actions**.
2. Vælg **Gennemgå Demokratiportalen** til venstre.
3. Klik **Run workflow**, og bekræft.
4. Åbn kørslen for at se loggen og downloade resultatets artifact.

Planlagte kørsler kan blive forsinkede eller fejle. Hvis ChatGPT-agenten gennemgår resultatet kl. 08.00, skal den derfor kontrollere, at filens periode passer til en kørsel den aktuelle mandag.

## Resultatfilen

`demokratiportalen_agent_data.json` indeholder blandt andet:

- `periode`: søgningens start- og slutdato.
- `antal_punkter` og `antal_moeder`: antal fundne punkter og møder.
- `soegelog`: de datoer, hvor søgningen returnerede en resultattabel.
- `problemer`: datoer, kommuner eller møder, der ikke kunne gennemgås sikkert.
- `punkter`: oplysninger om de fundne sager, herunder resuméer, status og links, hvor de er fundet.

Kontrollér altid `problemer` og de enkelte punkters status.

En dato uden resultattabel kan være en dag uden træffere, men kan også skyldes en fejl. En grøn GitHub-kørsel betyder derfor ikke nødvendigvis, at alle dage og resuméer er komplette.

Hvis der findes nul punkter, er workflowet indrettet til at bevare den tidligere resultatfil. Kontrollér derfor altid filens periode, før den bruges.

## Begrænsninger og kildekritik

- Søgningen bruger `"Referat" OR "Dagsorden"`. Det er ikke dokumenteret, at den finder alle relevante møder og punkter.
- Søgningen deles op på dage og ved 100 eller flere træffere på kommuner. En dag og kommune med 100 eller flere resultater kan stadig være afkortet og skal undersøges nærmere.
- Resuméerne er genereret af Demokratiportalen med AI. Brug dem som researchspor, og kontrollér fakta, tal og beslutningsstatus i kommunens originale materiale.
- Punkter kan mangle resumé eller være vanskelige at koble entydigt til en titel. Kontrollér punktets status og eventuelle fejl.
- Skeln mellem en indstilling i en kommende dagsorden og en politisk beslutning i et referat.
- Ved journalistisk anvendelse af data fra Demokratiportalen skal **Gravercentret, Danmarks Center for Undersøgende Journalistik**, nævnes som kilde. Følg portalens egne vilkår.

## Kør scrapern på egen computer

Scriptet kræver Python og pakken `websocket-client`.

Installér pakken:

```bash
python -m pip install websocket-client
